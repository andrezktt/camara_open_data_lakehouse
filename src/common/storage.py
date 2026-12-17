"""Clientes e utilitários para Object Storage S3 (SeaweedFS), Delta Lake e DuckDB."""

from typing import Any

import boto3
from botocore.client import BaseClient
from botocore.config import Config
from botocore.exceptions import ClientError

from src.common.config import Settings, get_settings
from src.common.logging import get_logger

logger = get_logger(__name__)


def get_s3_client(settings: Settings | None = None) -> BaseClient:
    """Cria cliente boto3 S3 configurado em path-style para o SeaweedFS."""
    cfg = settings or get_settings()
    return boto3.client(
        "s3",
        endpoint_url=cfg.s3_endpoint_url,
        aws_access_key_id=cfg.s3_access_key_id,
        aws_secret_access_key=cfg.s3_secret_access_key,
        region_name=cfg.s3_region,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=5,
            read_timeout=30,
        ),
    )


def ensure_buckets(settings: Settings | None = None) -> list[str]:
    """Garante de forma idempotente que os buckets bronze, silver e gold existem no SeaweedFS."""
    cfg = settings or get_settings()
    client = get_s3_client(cfg)
    created: list[str] = []

    for bucket in cfg.s3_buckets:
        try:
            client.head_bucket(Bucket=bucket)
            logger.info("s3_bucket_exists", bucket=bucket, endpoint=cfg.s3_endpoint_url)
        except ClientError as exc:
            error_code = str(exc.response.get("Error", {}).get("Code", ""))
            if error_code in {"404", "NoSuchBucket", "Not Found"}:
                client.create_bucket(Bucket=bucket)
                created.append(bucket)
                logger.info("s3_bucket_created", bucket=bucket, endpoint=cfg.s3_endpoint_url)
            else:
                raise

    return created


def delete_prefix(bucket: str, prefix: str, settings: Settings | None = None) -> int:
    """Remove todos os objetos sob um prefixo S3 (útil em limpezas de testes/smoke)."""
    cfg = settings or get_settings()
    client = get_s3_client(cfg)
    deleted_count = 0

    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        objects = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
        if objects:
            client.delete_objects(Bucket=bucket, Delete={"Objects": objects})
            deleted_count += len(objects)

    return deleted_count


def configure_duckdb_s3(con: Any, settings: Settings | None = None) -> None:
    """Configura credenciais e endpoint path-style do SeaweedFS S3 em uma conexão DuckDB."""
    cfg = settings or get_settings()
    con.execute("LOAD httpfs;")
    use_ssl = "true" if cfg.s3_use_ssl else "false"
    con.execute(
        f"""
        CREATE OR REPLACE SECRET seaweed_s3 (
            TYPE S3,
            KEY_ID '{cfg.s3_access_key_id}',
            SECRET '{cfg.s3_secret_access_key}',
            REGION '{cfg.s3_region}',
            ENDPOINT '{cfg.duckdb_s3_endpoint}',
            URL_STYLE 'path',
            USE_SSL {use_ssl}
        );
        """
    )
