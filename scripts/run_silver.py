"""CLI para processamento Bronze -> Silver (Delta Lake no SeaweedFS + silver_staging no PostgreSQL)."""

from __future__ import annotations

import argparse
import json
import sys

from src.common.config import get_settings
from src.common.logging import configure_logging, get_logger
from src.silver.pipeline import SILVER_TABLES, run_silver_pipeline

ENTITY_GROUPS: dict[str, tuple[str, ...]] = {
    "all": SILVER_TABLES,
    "reference": ("legislaturas", "partidos", "deputados"),
    "despesas": ("despesas_ceap",),
    "proposicoes": ("proposicoes", "proposicoes_autores", "proposicoes_temas"),
    "votacoes": ("votacoes", "votacoes_votos"),
}

VALID_CHOICES = tuple(sorted(set(ENTITY_GROUPS.keys()) | set(SILVER_TABLES)))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Executa transformações Bronze -> Silver (Delta Lake + PostgreSQL silver_staging)."
    )
    parser.add_argument(
        "--entities",
        nargs="+",
        choices=VALID_CHOICES,
        default=["all"],
        help="Grupos ou tabelas Silver a processar (ex.: all, reference, despesas, proposicoes, votacoes).",
    )
    parser.add_argument(
        "--years",
        nargs="+",
        type=int,
        default=None,
        help="Filtra partições anuais da Bronze (ex.: --years 2025). Omita para processar todos os anos na Bronze.",
    )
    parser.add_argument(
        "--skip-pg-sync",
        action="store_true",
        help="Pula sincronização com PostgreSQL (escreve apenas Delta Lake no SeaweedFS).",
    )
    return parser.parse_args(argv)


def _resolve_tables(selected: list[str]) -> list[str]:
    ordered: list[str] = []
    for item in selected:
        targets = ENTITY_GROUPS.get(item, (item,))
        for tbl in targets:
            if tbl not in ordered:
                ordered.append(tbl)
    return ordered


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger("run_silver")

    tables = _resolve_tables(args.entities)
    logger.info(
        "silver_pipeline_started",
        tables=tables,
        years=args.years,
        sync_postgres=not args.skip_pg_sync,
    )

    reports = run_silver_pipeline(
        tables=tables,
        years=args.years,
        sync_postgres=not args.skip_pg_sync,
        settings=settings,
    )

    output = {
        "tables_processed": len(reports),
        "summary": [report.to_dict() for report in reports],
    }
    print(json.dumps(output, indent=2, ensure_ascii=False))
    logger.info("silver_pipeline_completed", tables_processed=len(reports))
    return 0


if __name__ == "__main__":
    sys.exit(main())
