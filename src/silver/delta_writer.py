"""Escrita e leitura de tabelas Delta Lake (delta-rs) da camada Silver no SeaweedFS S3."""

from __future__ import annotations

from dataclasses import dataclass

import polars as pl
from deltalake import DeltaTable, write_deltalake

from src.common.config import Settings, get_settings
from src.common.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class SilverWriteResult:
    """Métricas estruturadas de escrita de uma tabela Delta na camada Silver."""

    table_name: str
    uri: str
    delta_version: int
    bronze_rows_read: int
    silver_rows_written: int
    duplicates_removed: int


def silver_table_uri(table_name: str, settings: Settings | None = None) -> str:
    """Retorna URI S3 padronizada da tabela Delta na camada Silver."""
    cfg = settings or get_settings()
    return f"s3://{cfg.s3_bucket_silver}/{table_name}"


def write_silver_delta(
    table_name: str,
    df: pl.DataFrame,
    *,
    bronze_rows_read: int,
    duplicates_removed: int = 0,
    settings: Settings | None = None,
) -> SilverWriteResult:
    """Persiste DataFrame Polars como tabela Delta Lake idempotente no SeaweedFS."""
    cfg = settings or get_settings()
    uri = silver_table_uri(table_name, cfg)
    storage_options = cfg.deltalake_storage_options

    write_deltalake(
        uri,
        df.to_arrow(),
        mode="overwrite",
        schema_mode="overwrite",
        storage_options=storage_options,
    )

    dt = DeltaTable(uri, storage_options=storage_options)
    result = SilverWriteResult(
        table_name=table_name,
        uri=uri,
        delta_version=dt.version(),
        bronze_rows_read=bronze_rows_read,
        silver_rows_written=df.height,
        duplicates_removed=duplicates_removed,
    )
    logger.info(
        "silver_delta_written",
        table_name=result.table_name,
        uri=result.uri,
        delta_version=result.delta_version,
        bronze_rows_read=result.bronze_rows_read,
        silver_rows_written=result.silver_rows_written,
        duplicates_removed=result.duplicates_removed,
    )
    return result


def read_silver_delta(table_name: str, settings: Settings | None = None) -> pl.DataFrame:
    """Lê tabela Delta Lake da camada Silver no SeaweedFS."""
    cfg = settings or get_settings()
    uri = silver_table_uri(table_name, cfg)
    return pl.read_delta(uri, storage_options=cfg.deltalake_storage_options)
