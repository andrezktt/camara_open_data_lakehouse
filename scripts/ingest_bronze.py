"""CLI modular para ingestão da camada Bronze (API REST v2 + arquivos Bulk oficiais da Câmara)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime

from src.bronze.extractors import (
    ingest_deputados,
    ingest_deputados_detalhes,
    ingest_despesas_bulk,
    ingest_despesas_rest,
    ingest_legislaturas,
    ingest_partidos,
    ingest_proposicoes_autores_bulk,
    ingest_proposicoes_bulk,
    ingest_proposicoes_temas_bulk,
    ingest_votacoes_bulk,
    ingest_votacoes_rest,
    ingest_votacoes_votos_bulk,
    ingest_votacoes_votos_rest,
)
from src.bronze.http_client import CamaraHttpClient
from src.bronze.schemas import BronzeWriteResult
from src.bronze.writer import BronzeWriter
from src.common.config import get_settings
from src.common.logging import configure_logging, get_logger
from src.common.storage import ensure_buckets

VALID_ENTITIES = (
    "reference",
    "legislaturas",
    "partidos",
    "deputados",
    "despesas",
    "proposicoes",
    "votacoes",
    "all",
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ingestão resiliente da camada Bronze (Dados Abertos da Câmara dos Deputados)."
    )
    parser.add_argument(
        "--entities",
        nargs="+",
        choices=VALID_ENTITIES,
        default=["reference"],
        help="Entidades a ingerir (ex.: reference, despesas, proposicoes, votacoes, all).",
    )
    parser.add_argument(
        "--mode",
        choices=("bulk", "rest"),
        default="bulk",
        help="Modo de ingestão para despesas e votações: bulk (backfill anual) ou rest (incremental mensal).",
    )
    parser.add_argument(
        "--years",
        nargs="+",
        type=int,
        default=None,
        help="Lista de anos para backfill bulk (padrão: CAMARA_START_YEAR até ano atual).",
    )
    parser.add_argument(
        "--year",
        type=int,
        default=None,
        help="Ano único (atalho conveniente para modo rest mensal).",
    )
    parser.add_argument(
        "--month",
        type=int,
        default=None,
        help="Mês (1..12) obrigatório para despesas/votações em --mode rest.",
    )
    parser.add_argument(
        "--limit-deputados",
        type=int,
        default=None,
        help="Limita quantidade de deputados consultados em detalhes e despesas REST (útil para smoke tests).",
    )
    parser.add_argument(
        "--limit-votacoes",
        type=int,
        default=None,
        help="Limita quantidade de votações consultadas em votos REST (útil para smoke tests).",
    )
    return parser.parse_args(argv)


def _expand_entities(selected: list[str]) -> set[str]:
    expanded: set[str] = set()
    for item in selected:
        if item == "all":
            expanded.update({"legislaturas", "partidos", "deputados", "despesas", "proposicoes", "votacoes"})
        elif item == "reference":
            expanded.update({"legislaturas", "partidos", "deputados"})
        else:
            expanded.add(item)
    return expanded


def _resolve_years(args: argparse.Namespace, start_year: int) -> list[int]:
    if args.years:
        return sorted(set(args.years))
    if args.year is not None:
        return [args.year]
    current_year = datetime.now(UTC).year
    return list(range(start_year, current_year + 1))


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger("ingest_bronze")

    entities = _expand_entities(args.entities)
    years = _resolve_years(args, settings.camara_start_year)

    if args.mode == "rest" and ({"despesas", "votacoes"} & entities) and (args.year is None or args.month is None):
        logger.error("invalid_arguments", message="Para --mode rest em despesas/votacoes, informe --year e --month.")
        return 2

    ensure_buckets(settings)
    writer = BronzeWriter(settings=settings)
    results: list[BronzeWriteResult] = []
    deputado_ids: list[int] = []

    logger.info(
        "bronze_ingestion_started",
        entities=sorted(entities),
        mode=args.mode,
        years=years,
        month=args.month,
        limit_deputados=args.limit_deputados,
    )

    with CamaraHttpClient(settings=settings) as client:
        if "legislaturas" in entities:
            results.append(ingest_legislaturas(client, writer, settings))

        if "partidos" in entities:
            results.append(ingest_partidos(client, writer, settings))

        if "deputados" in entities:
            dep_res, deputado_ids = ingest_deputados(client, writer, settings)
            results.append(dep_res)
            results.append(
                ingest_deputados_detalhes(
                    client,
                    writer,
                    deputado_ids=deputado_ids,
                    settings=settings,
                    limit_deputados=args.limit_deputados,
                )
            )

        if "despesas" in entities:
            if args.mode == "bulk":
                for year in years:
                    results.append(ingest_despesas_bulk(client, writer, year=year, settings=settings))
            else:
                if not deputado_ids:
                    _, deputado_ids = ingest_deputados(client, writer, settings)
                results.append(
                    ingest_despesas_rest(
                        client,
                        writer,
                        year=args.year,
                        month=args.month,
                        deputado_ids=deputado_ids,
                        settings=settings,
                        limit_deputados=args.limit_deputados,
                    )
                )

        if "proposicoes" in entities:
            for year in years:
                results.append(ingest_proposicoes_bulk(client, writer, year=year, settings=settings))
                results.append(ingest_proposicoes_autores_bulk(client, writer, year=year, settings=settings))
                results.append(ingest_proposicoes_temas_bulk(client, writer, year=year, settings=settings))

        if "votacoes" in entities:
            if args.mode == "bulk":
                for year in years:
                    results.append(ingest_votacoes_bulk(client, writer, year=year, settings=settings))
                    results.append(ingest_votacoes_votos_bulk(client, writer, year=year, settings=settings))
            else:
                vot_res, votacao_ids = ingest_votacoes_rest(
                    client, writer, year=args.year, month=args.month, settings=settings
                )
                results.append(vot_res)
                results.append(
                    ingest_votacoes_votos_rest(
                        client,
                        writer,
                        year=args.year,
                        month=args.month,
                        votacao_ids=votacao_ids,
                        settings=settings,
                        limit_votacoes=args.limit_votacoes,
                    )
                )

    summary = [
        {
            "entity": r.entity,
            "source_mode": r.source_mode,
            "partition_key": r.partition_key,
            "record_count": r.record_count,
            "compressed_kb": round(r.compressed_bytes / 1024, 2),
            "uri": r.uri,
        }
        for r in results
    ]
    print(json.dumps({"batches_written": len(summary), "summary": summary}, indent=2, ensure_ascii=False))
    logger.info("bronze_ingestion_completed", batches_written=len(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
