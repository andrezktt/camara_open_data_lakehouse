"""Extratores da Cota Parlamentar (CEAP): Bulk anual oficial (ZIP) e REST incremental mensal."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from src.bronze.http_client import CamaraHttpClient
from src.bronze.schemas import BronzeWriteResult
from src.bronze.writer import BronzeWriter
from src.common.config import Settings, get_settings
from src.common.logging import get_logger

logger = get_logger(__name__)


def ingest_despesas_bulk(
    client: CamaraHttpClient,
    writer: BronzeWriter,
    year: int,
    settings: Settings | None = None,
) -> BronzeWriteResult:
    """Ingere despesas CEAP via arquivo anual oficial comprimido (Ano-{year}.json.zip)."""
    cfg = settings or get_settings()
    base_url = cfg.camara_cotas_bulk_base_url.rstrip("/")
    source_url = f"{base_url}/Ano-{year}.json.zip"

    records = client.download_zip_json_payload(source_url)
    return writer.write_records(
        entity="despesas_ceap",
        source_mode="bulk",
        source_url=source_url,
        records=records,
        partition_parts={"ano": year},
        params={"ano": year},
        contract_key="despesas_ceap_bulk",
    )


def ingest_despesas_rest(
    client: CamaraHttpClient,
    writer: BronzeWriter,
    year: int,
    month: int,
    deputado_ids: list[int],
    settings: Settings | None = None,
    limit_deputados: int | None = None,
) -> BronzeWriteResult:
    """Ingere despesas CEAP de forma incremental mensal via REST v2 (/deputados/{id}/despesas)."""
    if not 1 <= month <= 12:
        raise ValueError(f"Mês inválido: {month}. Deve estar entre 1 e 12.")

    cfg = settings or get_settings()
    target_ids = deputado_ids[:limit_deputados] if limit_deputados else list(deputado_ids)

    all_records: list[dict[str, Any]] = []
    failed_ids: list[int] = []

    def _fetch_deputado_month(dep_id: int) -> list[dict[str, Any]]:
        path = f"/deputados/{dep_id}/despesas"
        items = client.get_paginated(path, params={"ano": year, "mes": month})
        # O endpoint REST /deputados/{id}/despesas não inclui o id do deputado dentro de cada item;
        # preservamos o payload original e adicionamos apenas o metadado técnico de vínculo.
        enriched: list[dict[str, Any]] = []
        for item in items:
            row = dict(item)
            row.setdefault("_idDeputadoConsultado", dep_id)
            enriched.append(row)
        return enriched

    max_workers = max(1, cfg.camara_http_max_concurrency)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(_fetch_deputado_month, dep_id): dep_id for dep_id in target_ids}
        for future in as_completed(futures):
            dep_id = futures[future]
            try:
                all_records.extend(future.result())
            except Exception as exc:
                failed_ids.append(dep_id)
                logger.warning(
                    "despesas_rest_deputado_failed",
                    id_deputado=dep_id,
                    ano=year,
                    mes=month,
                    error=str(exc),
                )

    if target_ids and len(failed_ids) / len(target_ids) > 0.05:
        raise RuntimeError(
            f"Taxa de falha excessiva em despesas REST ({year}-{month:02d}): "
            f"{len(failed_ids)}/{len(target_ids)} deputados falharam."
        )

    return writer.write_records(
        entity="despesas_ceap",
        source_mode="rest",
        source_url=client.build_api_url("/deputados/{id}/despesas"),
        records=all_records,
        partition_parts={"ano": year, "mes": f"{month:02d}"},
        params={
            "ano": year,
            "mes": month,
            "requested_deputados_count": len(target_ids),
            "failed_deputados_count": len(failed_ids),
        },
        contract_key="despesas_ceap_rest",
    )
