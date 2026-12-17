"""Escritor e leitor imutável da camada Bronze (JSON comprimido GZIP + envelope de auditoria no SeaweedFS)."""

from __future__ import annotations

import gzip
import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from botocore.client import BaseClient

from src.bronze.schemas import (
    BronzeAuditEnvelope,
    BronzeAuditMetadata,
    BronzeWriteResult,
    SourceMode,
    validate_sample_contract,
)
from src.common.config import Settings, get_settings
from src.common.logging import get_logger
from src.common.storage import get_s3_client

logger = get_logger(__name__)


def compute_payload_sha256(records: list[dict[str, Any]]) -> str:
    """Calcula SHA-256 determinístico sobre a serialização canônica dos registros."""
    canonical = json.dumps(records, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class BronzeWriter:
    """Persiste lotes brutos imutáveis em s3://bronze com compressão GZIP e auditoria completa."""

    def __init__(
        self,
        settings: Settings | None = None,
        s3_client: BaseClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.bucket = self.settings.s3_bucket_bronze
        self._s3 = s3_client or get_s3_client(self.settings)

    @staticmethod
    def build_key(
        entity: str,
        source_mode: SourceMode,
        partition_parts: dict[str, Any] | None = None,
        run_dt: datetime | None = None,
    ) -> str:
        """Constrói caminho S3 particionado e imutável para um lote da camada Bronze."""
        ts = (run_dt or datetime.now(UTC)).astimezone(UTC)
        segments = [entity, f"source={source_mode}"]
        if partition_parts:
            for key, value in partition_parts.items():
                segments.append(f"{key}={value}")
        segments.append(f"run_date={ts.strftime('%Y-%m-%d')}")
        filename = f"{entity}_{ts.strftime('%Y%m%dT%H%M%SZ')}.json.gz"
        segments.append(filename)
        return "/".join(segments)

    def write_records(
        self,
        *,
        entity: str,
        source_mode: SourceMode,
        source_url: str,
        records: list[dict[str, Any]],
        partition_parts: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        contract_key: str | None = None,
        run_dt: datetime | None = None,
    ) -> BronzeWriteResult:
        """Valida contrato leve, envolve em metadados de auditoria e grava .json.gz na Bronze."""
        validate_sample_contract(contract_key or entity, records)

        extracted_at = (run_dt or datetime.now(UTC)).astimezone(UTC)
        partition_key = (
            "/".join(f"{k}={v}" for k, v in partition_parts.items()) if partition_parts else "full"
        )
        payload_sha256 = compute_payload_sha256(records)

        envelope = BronzeAuditEnvelope(
            metadata=BronzeAuditMetadata(
                entity=entity,
                source_mode=source_mode,
                source_url=source_url,
                partition_key=partition_key,
                params=params or {},
                extracted_at=extracted_at,
                record_count=len(records),
                payload_sha256=payload_sha256,
            ),
            data=records,
        )

        raw_bytes = envelope.model_dump_json(by_alias=True).encode("utf-8")
        compressed_bytes = gzip.compress(raw_bytes, compresslevel=6)
        key = self.build_key(
            entity=entity,
            source_mode=source_mode,
            partition_parts=partition_parts,
            run_dt=extracted_at,
        )

        self._s3.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=compressed_bytes,
            ContentType="application/json",
            ContentEncoding="gzip",
            Metadata={
                "entity": entity,
                "source_mode": source_mode,
                "partition_key": partition_key,
                "record_count": str(len(records)),
                "payload_sha256": payload_sha256,
                "extracted_at": extracted_at.isoformat(),
            },
        )

        result = BronzeWriteResult(
            bucket=self.bucket,
            key=key,
            uri=f"s3://{self.bucket}/{key}",
            entity=entity,
            source_mode=source_mode,
            partition_key=partition_key,
            record_count=len(records),
            compressed_bytes=len(compressed_bytes),
            payload_sha256=payload_sha256,
            extracted_at=extracted_at,
        )
        logger.info(
            "bronze_batch_written",
            entity=result.entity,
            source_mode=result.source_mode,
            partition_key=result.partition_key,
            record_count=result.record_count,
            compressed_kb=round(result.compressed_bytes / 1024, 2),
            uri=result.uri,
        )
        return result

    def read_envelope(self, key: str) -> BronzeAuditEnvelope:
        """Lê e descomprime um arquivo .json.gz da camada Bronze retornando o envelope validado."""
        response = self._s3.get_object(Bucket=self.bucket, Key=key)
        raw_bytes = gzip.decompress(response["Body"].read())
        return BronzeAuditEnvelope.model_validate_json(raw_bytes)

    def list_keys(self, prefix: str) -> list[str]:
        """Lista chaves ordenadas cronologicamente sob um prefixo na camada Bronze."""
        keys: list[str] = []
        paginator = self._s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                keys.append(obj["Key"])
        return sorted(keys)
