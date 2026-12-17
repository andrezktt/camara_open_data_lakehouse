"""Transformadores Silver para entidades de referência: legislaturas, partidos e deputados."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import polars as pl

from src.silver.transformers.utils import (
    clean_str,
    clean_upper,
    parse_date,
    parse_int,
)

LEGISLATURAS_SCHEMA: dict[str, pl.DataType] = {
    "id_legislatura": pl.Int64,
    "data_inicio": pl.Date,
    "data_fim": pl.Date,
    "uri": pl.Utf8,
    "silver_processed_at": pl.Datetime("us", "UTC"),
}

PARTIDOS_SCHEMA: dict[str, pl.DataType] = {
    "id_partido": pl.Int64,
    "sigla_partido": pl.Utf8,
    "nome_partido": pl.Utf8,
    "uri": pl.Utf8,
    "silver_processed_at": pl.Datetime("us", "UTC"),
}

DEPUTADOS_SCHEMA: dict[str, pl.DataType] = {
    "id_deputado": pl.Int64,
    "id_legislatura": pl.Int64,
    "nome_parlamentar": pl.Utf8,
    "nome_civil": pl.Utf8,
    "sexo": pl.Utf8,
    "data_nascimento": pl.Date,
    "escolaridade": pl.Utf8,
    "uf_nascimento": pl.Utf8,
    "municipio_nascimento": pl.Utf8,
    "uf_eleicao": pl.Utf8,
    "sigla_partido": pl.Utf8,
    "situacao": pl.Utf8,
    "condicao_eleitoral": pl.Utf8,
    "email": pl.Utf8,
    "url_foto": pl.Utf8,
    "has_detalhe_cadastral": pl.Boolean,
    "silver_processed_at": pl.Datetime("us", "UTC"),
}


def transform_legislaturas(records: list[dict[str, Any]]) -> tuple[pl.DataFrame, int]:
    """Padroniza e deduplica a tabela silver.legislaturas."""
    now = datetime.now(UTC)
    rows = [
        {
            "id_legislatura": parse_int(rec.get("id")),
            "data_inicio": parse_date(rec.get("dataInicio")),
            "data_fim": parse_date(rec.get("dataFim")),
            "uri": clean_str(rec.get("uri")),
            "silver_processed_at": now,
        }
        for rec in records
        if parse_int(rec.get("id")) is not None
    ]
    df = pl.DataFrame(rows, schema=LEGISLATURAS_SCHEMA) if rows else pl.DataFrame(schema=LEGISLATURAS_SCHEMA)
    before = df.height
    df = df.unique(subset=["id_legislatura"], keep="last").sort("id_legislatura")
    return df, before - df.height


def transform_partidos(records: list[dict[str, Any]]) -> tuple[pl.DataFrame, int]:
    """Padroniza e deduplica a tabela silver.partidos."""
    now = datetime.now(UTC)
    rows = [
        {
            "id_partido": parse_int(rec.get("id")),
            "sigla_partido": clean_upper(rec.get("sigla")),
            "nome_partido": clean_str(rec.get("nome")),
            "uri": clean_str(rec.get("uri")),
            "silver_processed_at": now,
        }
        for rec in records
        if parse_int(rec.get("id")) is not None
    ]
    df = pl.DataFrame(rows, schema=PARTIDOS_SCHEMA) if rows else pl.DataFrame(schema=PARTIDOS_SCHEMA)
    before = df.height
    df = df.unique(subset=["id_partido"], keep="last").sort("id_partido")
    return df, before - df.height


def transform_deputados(
    deputados_records: list[dict[str, Any]],
    detalhes_records: list[dict[str, Any]] | None = None,
) -> tuple[pl.DataFrame, int]:
    """Unifica listagem de deputados com detalhes cadastrais (sem expor CPF por LGPD)."""
    now = datetime.now(UTC)
    detalhes_by_id: dict[int, dict[str, Any]] = {}
    for det in detalhes_records or []:
        dep_id = parse_int(det.get("id"))
        if dep_id is not None:
            detalhes_by_id[dep_id] = det

    rows: list[dict[str, Any]] = []
    for rec in deputados_records:
        dep_id = parse_int(rec.get("id"))
        if dep_id is None:
            continue

        det = detalhes_by_id.get(dep_id)
        ultimo_status = det.get("ultimoStatus") if isinstance(det, dict) and isinstance(det.get("ultimoStatus"), dict) else {}

        rows.append(
            {
                "id_deputado": dep_id,
                "id_legislatura": parse_int(ultimo_status.get("idLegislatura") or rec.get("idLegislatura")),
                "nome_parlamentar": clean_str(ultimo_status.get("nome") or rec.get("nome")),
                "nome_civil": clean_str(det.get("nomeCivil")) if det else None,
                "sexo": clean_upper(det.get("sexo")) if det else None,
                "data_nascimento": parse_date(det.get("dataNascimento")) if det else None,
                "escolaridade": clean_str(det.get("escolaridade")) if det else None,
                "uf_nascimento": clean_upper(det.get("ufNascimento")) if det else None,
                "municipio_nascimento": clean_str(det.get("municipioNascimento")) if det else None,
                "uf_eleicao": clean_upper(ultimo_status.get("siglaUf") or rec.get("siglaUf")),
                "sigla_partido": clean_upper(ultimo_status.get("siglaPartido") or rec.get("siglaPartido")),
                "situacao": clean_str(ultimo_status.get("situacao")),
                "condicao_eleitoral": clean_str(ultimo_status.get("condicaoEleitoral")),
                "email": clean_str(ultimo_status.get("email") or rec.get("email")),
                "url_foto": clean_str(ultimo_status.get("urlFoto") or rec.get("urlFoto")),
                "has_detalhe_cadastral": det is not None,
                "silver_processed_at": now,
            }
        )

    df = pl.DataFrame(rows, schema=DEPUTADOS_SCHEMA) if rows else pl.DataFrame(schema=DEPUTADOS_SCHEMA)
    before = df.height
    df = df.unique(subset=["id_deputado"], keep="last").sort("id_deputado")
    return df, before - df.height
