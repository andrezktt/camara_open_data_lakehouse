"""Transformadores Silver para proposições legislativas, autores e temas."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import polars as pl

from src.silver.transformers.utils import (
    clean_str,
    clean_upper,
    extract_id_from_uri,
    parse_date,
    parse_datetime_utc,
    parse_int,
    pick_first,
)

PROPOSICOES_SCHEMA: dict[str, pl.DataType] = {
    "id_proposicao": pl.Int64,
    "sigla_tipo": pl.Utf8,
    "cod_tipo": pl.Int64,
    "numero": pl.Int64,
    "ano": pl.Int32,
    "ementa": pl.Utf8,
    "data_apresentacao": pl.Date,
    "status_tramitacao": pl.Utf8,
    "sigla_orgao_status": pl.Utf8,
    "data_hora_status": pl.Datetime("us", "UTC"),
    "url_inteiro_teor": pl.Utf8,
    "is_tipo_principal": pl.Boolean,
    "silver_processed_at": pl.Datetime("us", "UTC"),
}

PROPOSICOES_AUTORES_SCHEMA: dict[str, pl.DataType] = {
    "id_proposicao": pl.Int64,
    "id_deputado_autor": pl.Int64,
    "cod_tipo_autor": pl.Int64,
    "tipo_autor": pl.Utf8,
    "nome_autor": pl.Utf8,
    "sigla_partido_autor": pl.Utf8,
    "sigla_uf_autor": pl.Utf8,
    "ordem_assinatura": pl.Int32,
    "proponente": pl.Int32,
    "is_deputado": pl.Boolean,
    "silver_processed_at": pl.Datetime("us", "UTC"),
}

PROPOSICOES_TEMAS_SCHEMA: dict[str, pl.DataType] = {
    "id_proposicao": pl.Int64,
    "cod_tema": pl.Int64,
    "tema": pl.Utf8,
    "relevancia": pl.Int32,
    "silver_processed_at": pl.Datetime("us", "UTC"),
}


def transform_proposicoes(
    records: list[dict[str, Any]],
    tipos_principais: list[str] | None = None,
) -> tuple[pl.DataFrame, int]:
    """Padroniza e deduplica silver.proposicoes preservando flag is_tipo_principal."""
    now = datetime.now(UTC)
    allowed_tipos = {t.strip().upper() for t in (tipos_principais or ["PL", "PEC", "PLP", "MPV", "PDL", "PRC"])}

    rows: list[dict[str, Any]] = []
    for rec in records:
        prop_id = parse_int(pick_first(rec, "id", "idProposicao")) or extract_id_from_uri(rec.get("uri"))
        if prop_id is None:
            continue

        sigla_tipo = clean_upper(rec.get("siglaTipo"))
        ultimo_status = rec.get("ultimoStatus") if isinstance(rec.get("ultimoStatus"), dict) else {}

        rows.append(
            {
                "id_proposicao": prop_id,
                "sigla_tipo": sigla_tipo,
                "cod_tipo": parse_int(rec.get("codTipo")),
                "numero": parse_int(rec.get("numero")),
                "ano": parse_int(rec.get("ano")),
                "ementa": clean_str(rec.get("ementa")),
                "data_apresentacao": parse_date(rec.get("dataApresentacao")),
                "status_tramitacao": clean_str(
                    ultimo_status.get("descricaoSituacao") or rec.get("descricaoSituacao")
                ),
                "sigla_orgao_status": clean_upper(
                    ultimo_status.get("siglaOrgao") or rec.get("siglaOrgao")
                ),
                "data_hora_status": parse_datetime_utc(ultimo_status.get("dataHora")),
                "url_inteiro_teor": clean_str(rec.get("urlInteiroTeor")),
                "is_tipo_principal": bool(sigla_tipo and sigla_tipo in allowed_tipos),
                "silver_processed_at": now,
            }
        )

    df = pl.DataFrame(rows, schema=PROPOSICOES_SCHEMA) if rows else pl.DataFrame(schema=PROPOSICOES_SCHEMA)
    before = df.height
    df = df.unique(subset=["id_proposicao"], keep="last").sort(["ano", "id_proposicao"])
    return df, before - df.height


def transform_proposicoes_autores(records: list[dict[str, Any]]) -> tuple[pl.DataFrame, int]:
    """Padroniza vínculos de autoria entre proposições e parlamentares/órgãos."""
    now = datetime.now(UTC)
    rows: list[dict[str, Any]] = []

    for rec in records:
        prop_id = parse_int(pick_first(rec, "idProposicao")) or extract_id_from_uri(rec.get("uriProposicao"))
        if prop_id is None:
            continue

        uri_autor = clean_str(rec.get("uriAutor"))
        dep_id = parse_int(pick_first(rec, "idDeputadoAutor"))
        if dep_id is None and uri_autor and "/deputados/" in uri_autor:
            dep_id = extract_id_from_uri(uri_autor)

        rows.append(
            {
                "id_proposicao": prop_id,
                "id_deputado_autor": dep_id,
                "cod_tipo_autor": parse_int(rec.get("codTipoAutor")),
                "tipo_autor": clean_str(rec.get("tipoAutor")),
                "nome_autor": clean_str(rec.get("nomeAutor")),
                "sigla_partido_autor": clean_upper(rec.get("siglaPartidoAutor")),
                "sigla_uf_autor": clean_upper(rec.get("siglaUFAutor") or rec.get("siglaUfAutor")),
                "ordem_assinatura": parse_int(rec.get("ordemAssinatura"), default=0),
                "proponente": parse_int(rec.get("proponente"), default=0),
                "is_deputado": dep_id is not None,
                "silver_processed_at": now,
            }
        )

    df = (
        pl.DataFrame(rows, schema=PROPOSICOES_AUTORES_SCHEMA)
        if rows
        else pl.DataFrame(schema=PROPOSICOES_AUTORES_SCHEMA)
    )
    before = df.height
    df = df.unique(
        subset=["id_proposicao", "id_deputado_autor", "nome_autor", "ordem_assinatura"],
        keep="last",
    ).sort(["id_proposicao", "ordem_assinatura"])
    return df, before - df.height


def transform_proposicoes_temas(records: list[dict[str, Any]]) -> tuple[pl.DataFrame, int]:
    """Padroniza e deduplica temas temáticos das proposições legislativas."""
    now = datetime.now(UTC)
    rows: list[dict[str, Any]] = []

    for rec in records:
        prop_id = parse_int(pick_first(rec, "idProposicao")) or extract_id_from_uri(rec.get("uriProposicao"))
        tema = clean_str(rec.get("tema"))
        if prop_id is None or not tema:
            continue

        rows.append(
            {
                "id_proposicao": prop_id,
                "cod_tema": parse_int(rec.get("codTema")),
                "tema": tema,
                "relevancia": parse_int(rec.get("relevancia"), default=0),
                "silver_processed_at": now,
            }
        )

    df = (
        pl.DataFrame(rows, schema=PROPOSICOES_TEMAS_SCHEMA)
        if rows
        else pl.DataFrame(schema=PROPOSICOES_TEMAS_SCHEMA)
    )
    before = df.height
    df = df.unique(subset=["id_proposicao", "cod_tema", "tema"], keep="last").sort(["id_proposicao", "cod_tema"])
    return df, before - df.height
