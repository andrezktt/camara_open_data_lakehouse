"""Exporta tabelas Gold do PostgreSQL para Delta Lake em s3://gold/ no SeaweedFS (Archive Lakehouse)."""

from __future__ import annotations

import io
import json
import sys

import polars as pl
from deltalake import DeltaTable, write_deltalake
from psycopg import sql

from src.common.config import get_settings
from src.common.db import get_pg_connection
from src.common.logging import configure_logging, get_logger
from src.common.storage import ensure_buckets

GOLD_TABLES = (
    "dim_tempo",
    "dim_legislatura",
    "dim_partido",
    "dim_deputado",
    "dim_fornecedor",
    "dim_categoria_despesa",
    "dim_proposicao",
    "dim_votacao",
    "fct_despesas_ceap",
    "fct_proposicoes_autoria",
    "fct_votos_parlamentares",
    "mart_ceap_outliers",
    "mart_fornecedores_concentracao",
    "mart_perfil_parlamentar",
)


def export_table_to_gold_s3(table_name: str) -> dict[str, object]:
    """Exporta uma tabela gold.<tabela> do PostgreSQL para s3://gold/<tabela> em Delta Lake."""
    settings = get_settings()
    schema = settings.postgres_schema_gold

    buf = io.BytesIO()
    copy_query = sql.SQL(
        "COPY (SELECT * FROM {}) TO STDOUT (FORMAT CSV, HEADER TRUE, NULL '\\N')"
    ).format(sql.Identifier(schema, table_name))

    with get_pg_connection(settings) as conn, conn.cursor() as cur, cur.copy(copy_query) as copy:
        for chunk in copy:
            buf.write(chunk)

    buf.seek(0)
    string_overrides = {
        "documento_fornecedor_key": pl.Utf8,
        "documento_fornecedor_mascarado": pl.Utf8,
        "num_documento": pl.Utf8,
        "id_votacao": pl.Utf8,
        "cnae_principal_codigo": pl.Utf8,
        "ano_mes": pl.Utf8,
    }
    df = pl.read_csv(
        buf,
        null_values=["\\N"],
        infer_schema_length=50000,
        try_parse_dates=True,
        schema_overrides=string_overrides,
    )
    # delta-rs não aceita colunas Arrow de tipo Null (ex.: colunas reservadas para Etapa 7 BrasilAPI)
    null_cols = [name for name, dtype in df.schema.items() if dtype == pl.Null]
    if null_cols:
        df = df.with_columns([pl.col(col).cast(pl.Utf8) for col in null_cols])

    uri = f"s3://{settings.s3_bucket_gold}/{table_name}"
    storage_options = settings.deltalake_storage_options
    write_deltalake(
        uri,
        df.to_arrow(),
        mode="overwrite",
        schema_mode="overwrite",
        storage_options=storage_options,
    )
    dt = DeltaTable(uri, storage_options=storage_options)
    return {
        "table_name": table_name,
        "uri": uri,
        "delta_version": dt.version(),
        "rows_exported": df.height,
    }


def main() -> int:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger("export_gold_to_s3")

    ensure_buckets(settings)
    logger.info("gold_export_started", tables_count=len(GOLD_TABLES))

    summary = []
    for table_name in GOLD_TABLES:
        res = export_table_to_gold_s3(table_name)
        logger.info("gold_table_exported", **res)
        summary.append(res)

    print(json.dumps({"tables_exported": len(summary), "summary": summary}, indent=2, ensure_ascii=False))
    logger.info("gold_export_completed", tables_exported=len(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
