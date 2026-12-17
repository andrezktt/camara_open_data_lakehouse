"""Orquestração modular da camada Silver (Bronze -> Polars -> Delta Lake SeaweedFS -> PostgreSQL staging)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import polars as pl

from src.common.config import Settings, get_settings
from src.common.logging import get_logger
from src.common.storage import ensure_buckets
from src.silver.delta_writer import write_silver_delta
from src.silver.pg_sync import sync_dataframe_to_postgres
from src.silver.reader import BronzeReader
from src.silver.transformers import (
    transform_deputados,
    transform_despesas_ceap,
    transform_legislaturas,
    transform_partidos,
    transform_proposicoes,
    transform_proposicoes_autores,
    transform_proposicoes_temas,
    transform_votacoes,
    transform_votacoes_votos,
)

logger = get_logger(__name__)

SILVER_TABLES = (
    "legislaturas",
    "partidos",
    "deputados",
    "despesas_ceap",
    "proposicoes",
    "proposicoes_autores",
    "proposicoes_temas",
    "votacoes",
    "votacoes_votos",
)


@dataclass
class SilverTableReport:
    """Resumo auditável da execução Bronze -> Silver Delta -> Postgres staging para uma tabela."""

    table_name: str
    delta_uri: str
    delta_version: int
    bronze_rows_read: int
    silver_rows_written: int
    duplicates_removed: int
    postgres_rows_loaded: int | None = None
    extra_metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _persist_silver_table(
    *,
    table_name: str,
    df: pl.DataFrame,
    bronze_rows_read: int,
    duplicates_removed: int,
    settings: Settings,
    sync_postgres: bool,
    extra_metrics: dict[str, Any] | None = None,
) -> SilverTableReport:
    delta_res = write_silver_delta(
        table_name=table_name,
        df=df,
        bronze_rows_read=bronze_rows_read,
        duplicates_removed=duplicates_removed,
        settings=settings,
    )
    pg_rows = (
        sync_dataframe_to_postgres(table_name=table_name, df=df, settings=settings)
        if sync_postgres
        else None
    )
    return SilverTableReport(
        table_name=table_name,
        delta_uri=delta_res.uri,
        delta_version=delta_res.delta_version,
        bronze_rows_read=bronze_rows_read,
        silver_rows_written=delta_res.silver_rows_written,
        duplicates_removed=duplicates_removed,
        postgres_rows_loaded=pg_rows,
        extra_metrics=extra_metrics or {},
    )


def run_silver_table(
    table_name: str,
    *,
    years: list[int] | None = None,
    sync_postgres: bool = True,
    settings: Settings | None = None,
    reader: BronzeReader | None = None,
) -> SilverTableReport:
    """Processa uma única tabela da camada Silver de forma idempotente."""
    cfg = settings or get_settings()
    bronze_reader = reader or BronzeReader(settings=cfg)

    if table_name == "legislaturas":
        raw = bronze_reader.read_latest_records("legislaturas")
        df, dups = transform_legislaturas(raw)
        return _persist_silver_table(
            table_name=table_name,
            df=df,
            bronze_rows_read=len(raw),
            duplicates_removed=dups,
            settings=cfg,
            sync_postgres=sync_postgres,
        )

    if table_name == "partidos":
        raw = bronze_reader.read_latest_records("partidos")
        df, dups = transform_partidos(raw)
        return _persist_silver_table(
            table_name=table_name,
            df=df,
            bronze_rows_read=len(raw),
            duplicates_removed=dups,
            settings=cfg,
            sync_postgres=sync_postgres,
        )

    if table_name == "deputados":
        raw_dep = bronze_reader.read_latest_records("deputados")
        raw_det = bronze_reader.read_latest_records("deputados_detalhes")
        df, dups = transform_deputados(raw_dep, raw_det)
        enriched_count = int(df.filter(pl.col("has_detalhe_cadastral")).height) if df.height else 0
        return _persist_silver_table(
            table_name=table_name,
            df=df,
            bronze_rows_read=len(raw_dep),
            duplicates_removed=dups,
            settings=cfg,
            sync_postgres=sync_postgres,
            extra_metrics={"detalhes_enriquecidos": enriched_count},
        )

    if table_name == "despesas_ceap":
        raw = bronze_reader.read_latest_records("despesas_ceap", years=years)
        df, metrics = transform_despesas_ceap(raw)
        dups = int(metrics.pop("duplicates_removed", 0))
        return _persist_silver_table(
            table_name=table_name,
            df=df,
            bronze_rows_read=len(raw),
            duplicates_removed=dups,
            settings=cfg,
            sync_postgres=sync_postgres,
            extra_metrics=metrics,
        )

    if table_name == "proposicoes":
        raw = bronze_reader.read_latest_records("proposicoes", years=years)
        df, dups = transform_proposicoes(raw, tipos_principais=cfg.camara_proposicoes_tipos_list)
        principais = int(df.filter(pl.col("is_tipo_principal")).height) if df.height else 0
        return _persist_silver_table(
            table_name=table_name,
            df=df,
            bronze_rows_read=len(raw),
            duplicates_removed=dups,
            settings=cfg,
            sync_postgres=sync_postgres,
            extra_metrics={"tipos_principais_count": principais},
        )

    if table_name == "proposicoes_autores":
        raw = bronze_reader.read_latest_records("proposicoes_autores", years=years)
        df, dups = transform_proposicoes_autores(raw)
        return _persist_silver_table(
            table_name=table_name,
            df=df,
            bronze_rows_read=len(raw),
            duplicates_removed=dups,
            settings=cfg,
            sync_postgres=sync_postgres,
        )

    if table_name == "proposicoes_temas":
        raw = bronze_reader.read_latest_records("proposicoes_temas", years=years)
        df, dups = transform_proposicoes_temas(raw)
        return _persist_silver_table(
            table_name=table_name,
            df=df,
            bronze_rows_read=len(raw),
            duplicates_removed=dups,
            settings=cfg,
            sync_postgres=sync_postgres,
        )

    if table_name == "votacoes":
        raw = bronze_reader.read_latest_records("votacoes", years=years)
        df, dups = transform_votacoes(raw)
        return _persist_silver_table(
            table_name=table_name,
            df=df,
            bronze_rows_read=len(raw),
            duplicates_removed=dups,
            settings=cfg,
            sync_postgres=sync_postgres,
        )

    if table_name == "votacoes_votos":
        raw = bronze_reader.read_latest_records("votacoes_votos", years=years)
        df, dups = transform_votacoes_votos(raw)
        return _persist_silver_table(
            table_name=table_name,
            df=df,
            bronze_rows_read=len(raw),
            duplicates_removed=dups,
            settings=cfg,
            sync_postgres=sync_postgres,
        )

    raise ValueError(f"Tabela Silver desconhecida: {table_name}")


def run_silver_pipeline(
    tables: list[str],
    *,
    years: list[int] | None = None,
    sync_postgres: bool = True,
    settings: Settings | None = None,
) -> list[SilverTableReport]:
    """Executa o pipeline Silver em sequência para as tabelas selecionadas."""
    cfg = settings or get_settings()
    ensure_buckets(cfg)
    reader = BronzeReader(settings=cfg)

    reports: list[SilverTableReport] = []
    for table_name in tables:
        logger.info("silver_table_started", table_name=table_name, years=years)
        reports.append(
            run_silver_table(
                table_name,
                years=years,
                sync_postgres=sync_postgres,
                settings=cfg,
                reader=reader,
            )
        )
    return reports
