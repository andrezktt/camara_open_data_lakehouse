"""Leitor da camada Bronze (s3://bronze/) com resolução automática do snapshot mais recente por partição."""

from __future__ import annotations

import re
from typing import Any

from src.bronze.schemas import BronzeAuditEnvelope
from src.bronze.writer import BronzeWriter
from src.common.config import Settings, get_settings
from src.common.logging import get_logger

logger = get_logger(__name__)

_YEAR_SEGMENT_RE = re.compile(r"(?:^|/)ano=(\d{4})(?:/|$)")


def _partition_group_from_key(key: str) -> str:
    """Agrupa objetos da mesma entidade/source/partição ignorando run_date e nome do arquivo.

    Exemplo:
      despesas_ceap/source=bulk/ano=2025/run_date=2026-12-17/despesas_ceap_20261217T215809Z.json.gz
      -> despesas_ceap/source=bulk/ano=2025
    """
    parts = key.split("/")
    kept: list[str] = []
    for segment in parts[:-1]:
        if segment.startswith("run_date="):
            break
        kept.append(segment)
    return "/".join(kept)


def select_latest_keys_per_partition(
    keys: list[str],
    years: list[int] | None = None,
) -> list[str]:
    """Retorna apenas a chave mais recente (.json.gz) para cada (entidade, source, partição)."""
    allowed_years = set(years) if years else None
    latest_by_group: dict[str, str] = {}

    for key in sorted(keys):
        if not key.endswith(".json.gz"):
            continue
        if allowed_years is not None:
            year_match = _YEAR_SEGMENT_RE.search(key)
            if year_match and int(year_match.group(1)) not in allowed_years:
                continue

        group = _partition_group_from_key(key)
        # Como o nome do arquivo inclui YYYYMMDDTHHMMSSZ em UTC e run_date=YYYY-MM-DD,
        # a ordenação lexicográfica garante o snapshot mais recente.
        if group not in latest_by_group or key > latest_by_group[group]:
            latest_by_group[group] = key

    return sorted(latest_by_group.values())


class BronzeReader:
    """Carrega registros da camada Bronze a partir do SeaweedFS sem novas chamadas à API."""

    def __init__(
        self,
        settings: Settings | None = None,
        bronze_writer: BronzeWriter | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._writer = bronze_writer or BronzeWriter(settings=self.settings)

    def read_latest_envelopes(
        self,
        entity: str,
        years: list[int] | None = None,
    ) -> list[BronzeAuditEnvelope]:
        """Carrega os envelopes mais recentes de cada partição encontrada para a entidade."""
        all_keys = self._writer.list_keys(f"{entity}/")
        selected_keys = select_latest_keys_per_partition(all_keys, years=years)

        envelopes: list[BronzeAuditEnvelope] = []
        for key in selected_keys:
            envelopes.append(self._writer.read_envelope(key))

        logger.info(
            "bronze_envelopes_loaded",
            entity=entity,
            total_keys_found=len(all_keys),
            selected_partitions=len(selected_keys),
            total_records=sum(env.metadata.record_count for env in envelopes),
        )
        return envelopes

    def read_latest_records(
        self,
        entity: str,
        years: list[int] | None = None,
    ) -> list[dict[str, Any]]:
        """Retorna registros consolidados com metadados técnicos leves de origem Bronze."""
        envelopes = self.read_latest_envelopes(entity=entity, years=years)
        consolidated: list[dict[str, Any]] = []
        for env in envelopes:
            source_mode = env.metadata.source_mode
            extracted_at = env.metadata.extracted_at.isoformat()
            for item in env.data:
                row = dict(item)
                row["_bronze_source_mode"] = source_mode
                row["_bronze_extracted_at"] = extracted_at
                consolidated.append(row)
        return consolidated
