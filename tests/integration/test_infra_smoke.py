"""Smoke tests de integração da infraestrutura base (SeaweedFS S3, Delta Lake, DuckDB e PostgreSQL)."""

import json

import duckdb
import polars as pl
import pytest
from deltalake import DeltaTable, write_deltalake

from src.common.config import get_settings
from src.common.db import check_postgres_health, get_pg_connection
from src.common.storage import (
    configure_duckdb_s3,
    delete_prefix,
    ensure_buckets,
    get_s3_client,
)


@pytest.mark.integration
def test_seaweedfs_s3_roundtrip() -> None:
    """Valida criação idempotente de buckets e leitura/escrita S3 no SeaweedFS."""
    settings = get_settings()
    ensure_buckets(settings)

    s3 = get_s3_client(settings)
    key = "_infra_smoke/ping.json"
    payload = {"status": "ok", "layer": "bronze"}

    try:
        s3.put_object(
            Bucket=settings.s3_bucket_bronze,
            Key=key,
            Body=json.dumps(payload).encode("utf-8"),
            ContentType="application/json",
        )
        response = s3.get_object(Bucket=settings.s3_bucket_bronze, Key=key)
        loaded = json.loads(response["Body"].read().decode("utf-8"))
        assert loaded == payload
    finally:
        delete_prefix(settings.s3_bucket_bronze, "_infra_smoke/", settings)


@pytest.mark.integration
def test_seaweedfs_deltalake_and_duckdb_roundtrip() -> None:
    """Valida escrita/append Delta Lake (delta-rs) no SeaweedFS e leitura via Polars e DuckDB."""
    settings = get_settings()
    ensure_buckets(settings)

    prefix = "_infra_smoke_delta"
    table_uri = f"s3://{settings.s3_bucket_silver}/{prefix}"
    storage_options = settings.deltalake_storage_options

    df_v0 = pl.DataFrame(
        {
            "id_deputado": [1, 2],
            "sigla_uf": ["SP", "MG"],
            "valor_liquido": [1500.50, 2300.00],
        }
    )
    df_v1 = pl.DataFrame(
        {
            "id_deputado": [3],
            "sigla_uf": ["RJ"],
            "valor_liquido": [950.25],
        }
    )

    try:
        write_deltalake(
            table_uri,
            df_v0.to_arrow(),
            mode="overwrite",
            storage_options=storage_options,
        )
        write_deltalake(
            table_uri,
            df_v1.to_arrow(),
            mode="append",
            storage_options=storage_options,
        )

        dt = DeltaTable(table_uri, storage_options=storage_options)
        assert dt.version() == 1

        df_polars = pl.read_delta(table_uri, storage_options=storage_options).sort("id_deputado")
        assert df_polars.height == 3
        assert df_polars["valor_liquido"].sum() == pytest.approx(4750.75)

        # Valida leitura direta dos arquivos Parquet da tabela Delta no SeaweedFS via DuckDB
        parquet_glob = f"s3://{settings.s3_bucket_silver}/{prefix}/*.parquet"
        with duckdb.connect(":memory:") as con:
            configure_duckdb_s3(con, settings)
            row_count, total_val = con.execute(
                f"SELECT COUNT(*), SUM(valor_liquido) FROM read_parquet('{parquet_glob}')"
            ).fetchone()
            assert row_count == 3
            assert total_val == pytest.approx(4750.75)
    finally:
        delete_prefix(settings.s3_bucket_silver, f"{prefix}/", settings)


@pytest.mark.integration
def test_postgres_schemas_and_dagster_db() -> None:
    """Valida conectividade ao PostgreSQL, schemas silver_staging/gold e banco dagster_meta."""
    settings = get_settings()
    status = check_postgres_health(settings)

    assert status.connected is True
    assert set(status.schemas_found) == {
        settings.postgres_schema_staging,
        settings.postgres_schema_gold,
    }
    assert status.dagster_db_exists is True

    with get_pg_connection(settings) as conn, conn.cursor() as cur:
        cur.execute("SELECT 1")
        assert cur.fetchone() == (1,)
