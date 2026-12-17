"""Extratores de votações e votos nominais (Bulk anual oficial e REST incremental mensal)."""

from __future__ import annotations

import calendar
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from src.bronze.http_client import CamaraHttpClient
from src.bronze.schemas import BronzeWriteResult
from src.bronze.writer import BronzeWriter
from src.common.config import Settings, get_settings
from src.common.logging import get_logger

logger = get_logger(__name__)


def ingest_votacoes_bulk(
    client: CamaraHttpClient,
    writer: BronzeWriter,
    year: int,
    settings: Settings | None = None,
) -> BronzeWriteResult:
    """Ingere votações do ano via Bulk JSON oficial."""
    cfg = settings or get_settings()
    base_url = cfg.camara_bulk_base_url.rstrip("/")
    source_url = f"{base_url}/votacoes/json/votacoes-{year}.json"
    records = client.download_json_payload(source_url)

    return writer.write_records(
        entity="votacoes",
        source_mode="bulk",
        source_url=source_url,
        records=records,
        partition_parts={"ano": year},
        params={"ano": year},
    )


def ingest_votacoes_votos_bulk(
    client: CamaraHttpClient,
    writer: BronzeWriter,
    year: int,
    settings: Settings | None = None,
) -> BronzeWriteResult:
    """Ingere votos nominais individuais do ano via Bulk JSON oficial."""
    cfg = settings or get_settings()
    base_url = cfg.camara_bulk_base_url.rstrip("/")
    source_url = f"{base_url}/votacoesVotos/json/votacoesVotos-{year}.json"
    records = client.download_json_payload(source_url)

    return writer.write_records(
        entity="votacoes_votos",
        source_mode="bulk",
        source_url=source_url,
        records=records,
        partition_parts={"ano": year},
        params={"ano": year},
    )


def ingest_votacoes_rest(
    client: CamaraHttpClient,
    writer: BronzeWriter,
    year: int,
    month: int,
    settings: Settings | None = None,
) -> tuple[BronzeWriteResult, list[str]]:
    """Ingere votações de um mês via REST v2 (/votacoes?dataInicio=...&dataFim=...)."""
    if not 1 <= month <= 12:
        raise ValueError(f"Mês inválido: {month}. Deve estar entre 1 e 12.")

    _ = settings or get_settings()
    last_day = calendar.monthrange(year, month)[1]
    data_inicio = f"{year}-{month:02d}-01"
    data_fim = f"{year}-{month:02d}-{last_day:02d}"
    path = "/votacoes"
    params = {"dataInicio": data_inicio, "dataFim": data_fim}

    records = client.get_paginated(path, params=params)
    result = writer.write_records(
        entity="votacoes",
        source_mode="rest",
        source_url=client.build_api_url(path),
        records=records,
        partition_parts={"ano": year, "mes": f"{month:02d}"},
        params=params,
    )
    votacao_ids = [str(rec["id"]) for rec in records if rec.get("id")]
    return result, votacao_ids


def ingest_votacoes_votos_rest(
    client: CamaraHttpClient,
    writer: BronzeWriter,
    year: int,
    month: int,
    votacao_ids: list[str],
    settings: Settings | None = None,
    limit_votacoes: int | None = None,
) -> BronzeWriteResult:
    """Ingere votos nominais individuais via REST v2 (/votacoes/{id}/votos)."""
    if not 1 <= month <= 12:
        raise ValueError(f"Mês inválido: {month}. Deve estar entre 1 e 12.")

    cfg = settings or get_settings()
    target_ids = votacao_ids[:limit_votacoes] if limit_votacoes else list(votacao_ids)

    all_votes: list[dict[str, Any]] = []
    failed_ids: list[str] = []

    def _fetch_votes(vot_id: str) -> list[dict[str, Any]]:
        payload = client.get_json(f"/votacoes/{vot_id}/votos")
        dados = payload.get("dados", [])
        if not isinstance(dados, list):
            return []
        enriched: list[dict[str, Any]] = []
        for vote in dados:
            row = dict(vote)
            row.setdefault("_idVotacaoConsultada", vot_id)
            enriched.append(row)
        return enriched

    max_workers = max(1, cfg.camara_http_max_concurrency)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(_fetch_votes, vot_id): vot_id for vot_id in target_ids}
        for future in as_completed(futures):
            vot_id = futures[future]
            try:
                all_votes.extend(future.result())
            except Exception as exc:
                failed_ids.append(vot_id)
                logger.warning("votacao_votos_failed", id_votacao=vot_id, error=str(exc))

    if target_ids and len(failed_ids) / len(target_ids) > 0.10:
        raise RuntimeError(
            f"Taxa de falha excessiva em votacoes_votos REST ({year}-{month:02d}): "
            f"{len(failed_ids)}/{len(target_ids)} votações falharam."
        )

    return writer.write_records(
        entity="votacoes_votos",
        source_mode="rest",
        source_url=client.build_api_url("/votacoes/{id}/votos"),
        records=all_votes,
        partition_parts={"ano": year, "mes": f"{month:02d}"},
        params={
            "ano": year,
            "mes": month,
            "requested_votacoes_count": len(target_ids),
            "failed_votacoes_count": len(failed_ids),
        },
    )
