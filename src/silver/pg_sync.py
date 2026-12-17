"""Sincronização atômica e idempotente Silver Delta -> PostgreSQL (schema silver_staging)."""

from __future__ import annotations

import io

import polars as pl
from psycopg import sql

from src.common.config import Settings, get_settings
from src.common.db import get_pg_connection
from src.common.logging import get_logger

logger = get_logger(__name__)

MONETARY_COLUMNS = frozenset({"valor_documento", "valor_glosa", "valor_liquido"})


def polars_dtype_to_pg_type(col_name: str, dtype: pl.DataType) -> str:
    """Mapeia tipo Polars para tipo PostgreSQL preservando precisão contábil em colunas BRL."""
    if col_name in MONETARY_COLUMNS:
        return "NUMERIC(14,2)"
    if dtype in (pl.Int64, pl.UInt32, pl.UInt64):
        return "BIGINT"
    if dtype in (pl.Int8, pl.Int16, pl.Int32, pl.UInt8, pl.UInt16):
        return "INTEGER"
    if dtype in (pl.Float32, pl.Float64):
        return "DOUBLE PRECISION"
    if dtype == pl.Boolean:
        return "BOOLEAN"
    if dtype == pl.Date:
        return "DATE"
    if isinstance(dtype, pl.Datetime):
        return "TIMESTAMPTZ"
    return "TEXT"


def _build_column_definitions(df: pl.DataFrame) -> list[tuple[str, str]]:
    return [(name, polars_dtype_to_pg_type(name, dtype)) for name, dtype in df.schema.items()]


def sync_dataframe_to_postgres(
    table_name: str,
    df: pl.DataFrame,
    settings: Settings | None = None,
    schema: str | None = None,
) -> int:
    """Sincroniza DataFrame Silver para silver_staging.<tabela> de forma atômica via COPY."""
    cfg = settings or get_settings()
    target_schema = schema or cfg.postgres_schema_staging
    col_defs = _build_column_definitions(df)

    # Serializa em CSV em memória com marcador NULL explícito \N para carga rápida via COPY
    csv_buffer = io.StringIO()
    df.write_csv(csv_buffer, include_header=True, null_value="\\N")
    csv_payload = csv_buffer.getvalue()

    with get_pg_connection(cfg) as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute(
            sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(target_schema))
        )

        # Verifica se a tabela já existe com exatamente as mesmas colunas; se o DDL mudou, recria
        cur.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s
            ORDER BY ordinal_position
            """,
            (target_schema, table_name),
        )
        existing_cols = [row[0] for row in cur.fetchall()]
        expected_cols = [name for name, _ in col_defs]

        table_ident = sql.Identifier(target_schema, table_name)

        if existing_cols and existing_cols != expected_cols:
            cur.execute(sql.SQL("DROP TABLE {} CASCADE").format(table_ident))
            existing_cols = []

        if not existing_cols:
            cols_sql = sql.SQL(", ").join(
                sql.SQL("{} {}").format(sql.Identifier(name), sql.SQL(pg_type))
                for name, pg_type in col_defs
            )
            cur.execute(sql.SQL("CREATE TABLE {} ({})").format(table_ident, cols_sql))
        else:
            cur.execute(sql.SQL("TRUNCATE TABLE {}").format(table_ident))

        if df.height > 0:
            copy_stmt = sql.SQL(
                "COPY {} ({}) FROM STDIN (FORMAT CSV, HEADER TRUE, NULL '\\N')"
            ).format(
                table_ident,
                sql.SQL(", ").join(sql.Identifier(name) for name in expected_cols),
            )
            with cur.copy(copy_stmt) as copy:
                copy.write(csv_payload)

        cur.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(table_ident))
        row_count = int(cur.fetchone()[0])

    logger.info(
        "silver_postgres_synced",
        schema=target_schema,
        table_name=table_name,
        rows_loaded=row_count,
    )
    return row_count
