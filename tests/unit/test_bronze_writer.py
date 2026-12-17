"""Testes unitários do BronzeWriter (compressão .json.gz, envelope de auditoria e paths S3)."""

import io
from datetime import UTC, datetime
from typing import Any

import pytest

from src.bronze.writer import BronzeWriter, compute_payload_sha256
from src.common.config import Settings


class _InMemoryS3Client:
    """Mock mínimo de boto3 S3 para validar serialização e metadados sem rede."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], dict[str, Any]] = {}

    def put_object(self, **kwargs: Any) -> dict[str, Any]:
        self.objects[(kwargs["Bucket"], kwargs["Key"])] = kwargs
        return {"ETag": "mock-etag"}

    def get_object(self, Bucket: str, Key: str) -> dict[str, Any]:
        obj = self.objects[(Bucket, Key)]
        return {"Body": io.BytesIO(obj["Body"])}


@pytest.mark.unit
def test_bronze_writer_roundtrip_and_audit_metadata() -> None:
    """Valida layout particionado, gzip, SHA-256 determinístico e envelope de auditoria."""
    settings = Settings(_env_file=None, s3_bucket_bronze="bronze")
    fake_s3 = _InMemoryS3Client()
    writer = BronzeWriter(settings=settings, s3_client=fake_s3)

    run_dt = datetime(2026, 12, 17, 18, 30, 0, tzinfo=UTC)
    records = [
        {"id": 57, "dataInicio": "2023-02-01", "dataFim": "2027-01-31", "extraField": "ok"},
    ]

    result = writer.write_records(
        entity="legislaturas",
        source_mode="rest",
        source_url="https://dadosabertos.camara.leg.br/api/v2/legislaturas",
        records=records,
        partition_parts={"legislatura": 57},
        params={"itens": 100},
        run_dt=run_dt,
    )

    assert result.key == "legislaturas/source=rest/legislatura=57/run_date=2026-12-17/legislaturas_20261217T183000Z.json.gz"
    assert result.uri == f"s3://bronze/{result.key}"
    assert result.record_count == 1
    assert result.payload_sha256 == compute_payload_sha256(records)

    stored = fake_s3.objects[("bronze", result.key)]
    assert stored["ContentEncoding"] == "gzip"
    assert stored["Metadata"]["record_count"] == "1"
    assert stored["Metadata"]["payload_sha256"] == result.payload_sha256

    envelope = writer.read_envelope(result.key)
    assert envelope.metadata.entity == "legislaturas"
    assert envelope.metadata.source_mode == "rest"
    assert envelope.metadata.partition_key == "legislatura=57"
    assert envelope.data == records
