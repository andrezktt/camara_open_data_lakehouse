"""Smoke test de integração da camada Bronze no SeaweedFS (gravação e leitura de envelope .json.gz)."""

import pytest

from src.bronze.writer import BronzeWriter
from src.common.config import get_settings
from src.common.storage import delete_prefix, ensure_buckets


@pytest.mark.integration
def test_bronze_writer_seaweedfs_roundtrip() -> None:
    """Valida gravação imutável .json.gz, listagem e leitura do envelope Bronze no SeaweedFS."""
    settings = get_settings()
    ensure_buckets(settings)
    writer = BronzeWriter(settings=settings)
    entity = "_bronze_smoke"
    records = [
        {"id": 1, "descricao": "Registro de teste com acentuação: Câmara dos Deputados"},
        {"id": 2, "valorLiquido": -150.50},
    ]

    try:
        res = writer.write_records(
            entity=entity,
            source_mode="rest",
            source_url="https://dadosabertos.camara.leg.br/api/v2/smoke",
            records=records,
            partition_parts={"ano": 2025, "mes": "01"},
            params={"smoke": True},
        )
        keys = writer.list_keys(f"{entity}/")
        assert res.key in keys

        envelope = writer.read_envelope(res.key)
        assert envelope.metadata.entity == entity
        assert envelope.metadata.record_count == 2
        assert envelope.metadata.payload_sha256 == res.payload_sha256
        assert envelope.data == records
    finally:
        delete_prefix(settings.s3_bucket_bronze, f"{entity}/", settings)
