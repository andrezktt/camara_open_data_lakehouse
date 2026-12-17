"""Extratores Bulk JSON oficiais para proposições legislativas, autores e temas."""

from __future__ import annotations

from src.bronze.http_client import CamaraHttpClient
from src.bronze.schemas import BronzeWriteResult
from src.bronze.writer import BronzeWriter
from src.common.config import Settings, get_settings


def _ingest_proposicoes_dataset(
    *,
    client: CamaraHttpClient,
    writer: BronzeWriter,
    year: int,
    entity: str,
    folder_name: str,
    file_prefix: str,
    settings: Settings | None = None,
) -> BronzeWriteResult:
    cfg = settings or get_settings()
    base_url = cfg.camara_bulk_base_url.rstrip("/")
    source_url = f"{base_url}/{folder_name}/json/{file_prefix}-{year}.json"
    records = client.download_json_payload(source_url)

    return writer.write_records(
        entity=entity,
        source_mode="bulk",
        source_url=source_url,
        records=records,
        partition_parts={"ano": year},
        params={"ano": year},
    )


def ingest_proposicoes_bulk(
    client: CamaraHttpClient,
    writer: BronzeWriter,
    year: int,
    settings: Settings | None = None,
) -> BronzeWriteResult:
    """Ingere proposições apresentadas no ano via Bulk JSON oficial."""
    return _ingest_proposicoes_dataset(
        client=client,
        writer=writer,
        year=year,
        entity="proposicoes",
        folder_name="proposicoes",
        file_prefix="proposicoes",
        settings=settings,
    )


def ingest_proposicoes_autores_bulk(
    client: CamaraHttpClient,
    writer: BronzeWriter,
    year: int,
    settings: Settings | None = None,
) -> BronzeWriteResult:
    """Ingere autores de proposições do ano via Bulk JSON oficial."""
    return _ingest_proposicoes_dataset(
        client=client,
        writer=writer,
        year=year,
        entity="proposicoes_autores",
        folder_name="proposicoesAutores",
        file_prefix="proposicoesAutores",
        settings=settings,
    )


def ingest_proposicoes_temas_bulk(
    client: CamaraHttpClient,
    writer: BronzeWriter,
    year: int,
    settings: Settings | None = None,
) -> BronzeWriteResult:
    """Ingere temas de proposições do ano via Bulk JSON oficial."""
    return _ingest_proposicoes_dataset(
        client=client,
        writer=writer,
        year=year,
        entity="proposicoes_temas",
        folder_name="proposicoesTemas",
        file_prefix="proposicoesTemas",
        settings=settings,
    )
