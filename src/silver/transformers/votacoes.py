"""Transformadores Silver para votações e votos nominais individuais (REST + Bulk)."""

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

VOTACOES_SCHEMA: dict[str, pl.DataType] = {
    "id_votacao": pl.Utf8,
    "data_votacao": pl.Date,
    "data_hora_registro": pl.Datetime("us", "UTC"),
    "sigla_orgao": pl.Utf8,
    "aprovacao": pl.Int32,
    "votos_sim": pl.Int32,
    "votos_nao": pl.Int32,
    "votos_outros": pl.Int32,
    "descricao": pl.Utf8,
    "id_proposicao_principal": pl.Int64,
    "silver_processed_at": pl.Datetime("us", "UTC"),
}

VOTACOES_VOTOS_SCHEMA: dict[str, pl.DataType] = {
    "id_votacao": pl.Utf8,
    "id_deputado": pl.Int64,
    "id_legislatura": pl.Int64,
    "nome_deputado": pl.Utf8,
    "sigla_partido": pl.Utf8,
    "sigla_uf": pl.Utf8,
    "data_hora_voto": pl.Datetime("us", "UTC"),
    "tipo_voto": pl.Utf8,
    "is_voto_efetivo": pl.Boolean,
    "silver_processed_at": pl.Datetime("us", "UTC"),
}

VOTOS_EFETIVOS = frozenset({"SIM", "NÃO", "NAO", "ABSTENÇÃO", "ABSTENCAO", "OBSTRUÇÃO", "OBSTRUCAO"})


def transform_votacoes(records: list[dict[str, Any]]) -> tuple[pl.DataFrame, int]:
    """Padroniza e deduplica silver.votacoes (Bulk + REST)."""
    now = datetime.now(UTC)
    rows: list[dict[str, Any]] = []

    for rec in records:
        vot_id = clean_str(rec.get("id"))
        if not vot_id:
            continue

        # Em arquivos bulk, a proposição objeto pode vir aninhada ou via URI
        ultima_proposicao = rec.get("ultimaApresentacaoProposicao")
        prop_id = parse_int(rec.get("idProposicaoObjeto"))
        if prop_id is None and isinstance(ultima_proposicao, dict):
            prop_id = extract_id_from_uri(ultima_proposicao.get("uriProposicaoCitada"))
        if prop_id is None:
            prop_id = extract_id_from_uri(rec.get("uriProposicaoObjeto"))

        rows.append(
            {
                "id_votacao": vot_id,
                "data_votacao": parse_date(rec.get("data")),
                "data_hora_registro": parse_datetime_utc(rec.get("dataHoraRegistro")),
                "sigla_orgao": clean_upper(rec.get("siglaOrgao")),
                "aprovacao": parse_int(rec.get("aprovacao")),
                "votos_sim": parse_int(rec.get("votosSim")),
                "votos_nao": parse_int(rec.get("votosNao")),
                "votos_outros": parse_int(rec.get("votosOutros")),
                "descricao": clean_str(rec.get("descricao")),
                "id_proposicao_principal": prop_id,
                "silver_processed_at": now,
            }
        )

    df = pl.DataFrame(rows, schema=VOTACOES_SCHEMA) if rows else pl.DataFrame(schema=VOTACOES_SCHEMA)
    before = df.height
    df = df.unique(subset=["id_votacao"], keep="last").sort(["data_votacao", "id_votacao"])
    return df, before - df.height


def transform_votacoes_votos(records: list[dict[str, Any]]) -> tuple[pl.DataFrame, int]:
    """Padroniza e deduplica silver.votacoes_votos (Bulk + REST)."""
    now = datetime.now(UTC)
    rows: list[dict[str, Any]] = []

    for rec in records:
        vot_id = clean_str(pick_first(rec, "idVotacao", "_idVotacaoConsultada"))
        dep_obj = rec.get("deputado_") if isinstance(rec.get("deputado_"), dict) else {}
        dep_id = parse_int(pick_first(dep_obj, "id") or pick_first(rec, "deputado_id", "idDeputado"))
        if not vot_id or dep_id is None:
            continue

        tipo_voto = clean_str(pick_first(rec, "voto", "tipoVoto"))
        tipo_voto_upper = tipo_voto.upper() if tipo_voto else ""

        rows.append(
            {
                "id_votacao": vot_id,
                "id_deputado": dep_id,
                "id_legislatura": parse_int(
                    pick_first(dep_obj, "idLegislatura") or rec.get("deputado_idLegislatura")
                ),
                "nome_deputado": clean_str(pick_first(dep_obj, "nome") or rec.get("deputado_nome")),
                "sigla_partido": clean_upper(
                    pick_first(dep_obj, "siglaPartido") or rec.get("deputado_siglaPartido")
                ),
                "sigla_uf": clean_upper(
                    pick_first(dep_obj, "siglaUf", "siglaUF") or rec.get("deputado_siglaUf")
                ),
                "data_hora_voto": parse_datetime_utc(
                    pick_first(rec, "dataHoraVoto", "dataRegistroVoto")
                ),
                "tipo_voto": tipo_voto,
                "is_voto_efetivo": tipo_voto_upper in VOTOS_EFETIVOS,
                "silver_processed_at": now,
            }
        )

    df = pl.DataFrame(rows, schema=VOTACOES_VOTOS_SCHEMA) if rows else pl.DataFrame(schema=VOTACOES_VOTOS_SCHEMA)
    before = df.height
    df = df.unique(subset=["id_votacao", "id_deputado"], keep="last").sort(["id_votacao", "id_deputado"])
    return df, before - df.height
