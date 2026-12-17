"""Teste de integração de idempotência da camada Silver (Delta Lake no SeaweedFS + silver_staging no Postgres)."""

import pytest
from psycopg import sql

from src.common.config import get_settings
from src.common.db import get_pg_connection
from src.common.storage import delete_prefix, ensure_buckets
from src.silver.delta_writer import read_silver_delta, write_silver_delta
from src.silver.pg_sync import sync_dataframe_to_postgres
from src.silver.transformers import transform_despesas_ceap


@pytest.mark.integration
def test_silver_delta_and_postgres_sync_are_idempotent() -> None:
    """Executa escrita Delta + sync Postgres 2x seguidas e comprova zero duplicidade e soma BRL idêntica."""
    settings = get_settings()
    ensure_buckets(settings)
    table_name = "_silver_smoke_despesas"

    sample_records = [
        {
            "_bronze_source_mode": "bulk",
            "idDeputado": 1001,
            "ano": 2025,
            "mes": 1,
            "codDocumento": 5001,
            "parcela": 0,
            "descricao": "PASSAGEM AÉREA",
            "fornecedor": "COMPANHIA AEREA SA",
            "cnpjCPF": "12345678000190",
            "valorDocumento": 1200.50,
            "valorGlosa": 0.50,
            "valorLiquido": 1200.00,
        },
        {
            "_bronze_source_mode": "bulk",
            "idDeputado": 1001,
            "ano": 2025,
            "mes": 1,
            "codDocumento": 5002,
            "parcela": 0,
            "descricao": "LOCAÇÃO",
            "fornecedor": "PESSOA FISICA",
            "cnpjCPF": "123.456.789-01",
            "valorDocumento": 800.00,
            "valorGlosa": 0.0,
            "valorLiquido": 800.00,
        },
    ]

    try:
        df, _ = transform_despesas_ceap(sample_records)

        # Execução 1
        res1 = write_silver_delta(table_name, df, bronze_rows_read=len(sample_records), settings=settings)
        pg_count_1 = sync_dataframe_to_postgres(table_name, df, settings=settings)

        # Execução 2 (reprocessamento idempotente)
        res2 = write_silver_delta(table_name, df, bronze_rows_read=len(sample_records), settings=settings)
        pg_count_2 = sync_dataframe_to_postgres(table_name, df, settings=settings)

        assert res1.silver_rows_written == 2
        assert res2.silver_rows_written == 2
        assert res2.delta_version == res1.delta_version + 1
        assert pg_count_1 == 2
        assert pg_count_2 == 2

        df_delta = read_silver_delta(table_name, settings=settings)
        assert df_delta.height == 2
        assert float(df_delta["valor_liquido"].sum()) == pytest.approx(2000.00)

        with get_pg_connection(settings) as conn, conn.cursor() as cur:
            cur.execute(
                sql.SQL("SELECT COUNT(*), SUM(valor_liquido) FROM {}").format(
                    sql.Identifier(settings.postgres_schema_staging, table_name)
                )
            )
            count_pg, sum_pg = cur.fetchone()
            assert count_pg == 2
            assert float(sum_pg) == pytest.approx(2000.00)
    finally:
        delete_prefix(settings.s3_bucket_silver, f"{table_name}/", settings)
        with get_pg_connection(settings) as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute(
                sql.SQL("DROP TABLE IF EXISTS {}").format(
                    sql.Identifier(settings.postgres_schema_staging, table_name)
                )
            )
