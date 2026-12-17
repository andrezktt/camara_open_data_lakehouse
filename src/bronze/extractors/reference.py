"""Extratores REST v2 para entidades de referência: legislaturas, partidos e deputados."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from src.bronze.http_client import CamaraHttpClient
from src.bronze.schemas import BronzeWriteResult
from src.bronze.writer import BronzeWriter
from src.common.config import Settings, get_settings
from src.common.logging import get_logger

logger = get_logger(__name__)


def ingest_legislaturas(
    client: CamaraHttpClient,
    writer: BronzeWriter,
    settings: Settings | None = None,
) -> BronzeWriteResult:
    """Ingere o histórico de legislaturas via REST v2 (/legislaturas)."""
    _ = settings or get_settings()
    path = "/legislaturas"
    records = client.get_paginated(path)
    return writer.write_records(
        entity="legislaturas",
        source_mode="rest",
        source_url=client.build_api_url(path),
        records=records,
        params={"itens": 100},
    )


def ingest_partidos(
    client: CamaraHttpClient,
    writer: BronzeWriter,
    settings: Settings | None = None,
    legislatura_id: int | None = None,
) -> BronzeWriteResult:
    """Ingere partidos da legislatura via REST v2 (/partidos?idLegislatura=...)."""
    cfg = settings or get_settings()
    leg_id = legislatura_id or cfg.camara_legislatura_id
    path = "/partidos"
    params = {"idLegislatura": leg_id}
    records = client.get_paginated(path, params=params)
    return writer.write_records(
        entity="partidos",
        source_mode="rest",
        source_url=client.build_api_url(path),
        records=records,
        partition_parts={"legislatura": leg_id},
        params=params,
    )


def ingest_deputados(
    client: CamaraHttpClient,
    writer: BronzeWriter,
    settings: Settings | None = None,
    legislatura_id: int | None = None,
) -> tuple[BronzeWriteResult, list[int]]:
    """Ingere a listagem de deputados da legislatura (/deputados?idLegislatura=...) e retorna seus IDs."""
    cfg = settings or get_settings()
    leg_id = legislatura_id or cfg.camara_legislatura_id
    path = "/deputados"
    params = {"idLegislatura": leg_id}
    records = client.get_paginated(path, params=params)
    result = writer.write_records(
        entity="deputados",
        source_mode="rest",
        source_url=client.build_api_url(path),
        records=records,
        partition_parts={"legislatura": leg_id},
        params=params,
    )
    deputado_ids = sorted({int(rec["id"]) for rec in records if rec.get("id") is not None})
    return result, deputado_ids


def ingest_deputados_detalhes(
    client: CamaraHttpClient,
    writer: BronzeWriter,
    deputado_ids: list[int],
    settings: Settings | None = None,
    legislatura_id: int | None = None,
    limit_deputados: int | None = None,
) -> BronzeWriteResult:
    """Ingere o detalhamento cadastral (/deputados/{id}) com concorrência controlada e rate limit."""
    cfg = settings or get_settings()
    leg_id = legislatura_id or cfg.camara_legislatura_id
    target_ids = deputado_ids[:limit_deputados] if limit_deputados else list(deputado_ids)

    records: list[dict[str, Any]] = []
    failed_ids: list[int] = []

    def _fetch_one(dep_id: int) -> dict[str, Any]:
        payload = client.get_json(f"/deputados/{dep_id}")
        data = payload.get("dados")
        if not isinstance(data, dict):
            raise ValueError(f"Payload inesperado em /deputados/{dep_id}")
        return data

    max_workers = max(1, cfg.camara_http_max_concurrency)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(_fetch_one, dep_id): dep_id for dep_id in target_ids}
        for future in as_completed(futures):
            dep_id = futures[future]
            try:
                records.append(future.result())
            except Exception as exc:
                failed_ids.append(dep_id)
                logger.warning("deputado_detalhe_failed", id_deputado=dep_id, error=str(exc))

    records.sort(key=lambda r: int(r.get("id", 0)))

    if target_ids and (not records or len(failed_ids) / len(target_ids) > 0.05):
        raise RuntimeError(
            f"Taxa de falha excessiva em deputados_detalhes: {len(failed_ids)}/{len(target_ids)} falharam."
        )

    return writer.write_records(
        entity="deputados_detalhes",
        source_mode="rest",
        source_url=client.build_api_url("/deputados/{id}"),
        records=records,
        partition_parts={"legislatura": leg_id},
        params={
            "idLegislatura": leg_id,
            "requested_ids_count": len(target_ids),
            "failed_ids_count": len(failed_ids),
        },
    )
