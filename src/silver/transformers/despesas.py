"""Transformador Silver para Despesas da Cota Parlamentar (CEAP) com normalização REST + Bulk e LGPD."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any

import polars as pl

from src.silver.privacy import sanitize_fornecedor_documento
from src.silver.transformers.utils import (
    clean_str,
    clean_upper,
    parse_date,
    parse_float,
    parse_int,
    pick_first,
)

DESPESAS_CEAP_SCHEMA: dict[str, pl.DataType] = {
    "sk_despesa_hash": pl.Utf8,
    "id_deputado": pl.Int64,
    "id_legislatura": pl.Int64,
    "nome_parlamentar": pl.Utf8,
    "sigla_partido": pl.Utf8,
    "sigla_uf": pl.Utf8,
    "ano": pl.Int32,
    "mes": pl.Int32,
    "data_documento": pl.Date,
    "cod_documento": pl.Int64,
    "num_documento": pl.Utf8,
    "tipo_documento": pl.Utf8,
    "cod_lote": pl.Int64,
    "parcela": pl.Int32,
    "tipo_despesa": pl.Utf8,
    "nome_fornecedor": pl.Utf8,
    "documento_fornecedor_key": pl.Utf8,
    "documento_fornecedor_mascarado": pl.Utf8,
    "tipo_pessoa_fornecedor": pl.Utf8,
    "valor_documento": pl.Float64,
    "valor_glosa": pl.Float64,
    "valor_liquido": pl.Float64,
    "url_documento": pl.Utf8,
    "is_estorno": pl.Boolean,
    "has_glosa": pl.Boolean,
    "has_documento_fiscal": pl.Boolean,
    "is_lideranca_partidaria": pl.Boolean,
    "source_mode": pl.Utf8,
    "silver_processed_at": pl.Datetime("us", "UTC"),
}


def _compute_despesa_hash(
    *,
    id_deputado: int | None,
    nome_parlamentar: str | None,
    ano: int,
    mes: int,
    cod_documento: int,
    num_documento: str | None,
    parcela: int,
    tipo_despesa: str | None,
    documento_fornecedor_key: str,
    valor_documento: float,
    valor_liquido: float,
    cod_lote: int,
) -> str:
    """Gera chave determinística SHA-256 (32 chars) idêntica para o mesmo evento em Bulk e REST."""
    actor_key = str(id_deputado) if id_deputado is not None else (nome_parlamentar or "DESCONHECIDO")
    raw_key = "|".join(
        [
            actor_key,
            str(ano),
            f"{mes:02d}",
            str(cod_documento),
            (num_documento or "").upper(),
            str(parcela),
            (tipo_despesa or "").upper(),
            documento_fornecedor_key,
            f"{valor_documento:.2f}",
            f"{valor_liquido:.2f}",
            str(cod_lote),
        ]
    )
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:32]


def transform_despesas_ceap(
    records: list[dict[str, Any]],
) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Padroniza, aplica LGPD, cria flags de estorno/glosa e deduplica despesas CEAP (REST + Bulk)."""
    now = datetime.now(UTC)
    rows: list[dict[str, Any]] = []
    source_priorities: list[int] = []

    for rec in records:
        ano = parse_int(pick_first(rec, "ano", "numAno"))
        mes = parse_int(pick_first(rec, "mes", "numMes"))
        if ano is None or mes is None or not (1 <= mes <= 12):
            continue

        id_deputado = parse_int(
            pick_first(rec, "idDeputado", "ideCadastro", "_idDeputadoConsultado")
        )
        id_legislatura = parse_int(pick_first(rec, "codigoLegislatura", "codLegislatura", "legislatura"))
        nome_parlamentar = clean_str(pick_first(rec, "nomeParlamentar", "txNomeParlamentar"))
        sigla_partido = clean_upper(pick_first(rec, "siglaPartido", "sgPartido"))
        sigla_uf = clean_upper(pick_first(rec, "siglaUF", "siglaUf", "sgUF"))

        cod_documento = parse_int(pick_first(rec, "codDocumento", "ideDocumento"), default=0) or 0
        num_documento = clean_str(pick_first(rec, "numDocumento", "numero", "txtNumero"))
        tipo_documento = clean_str(pick_first(rec, "tipoDocumento", "indTipoDocumento"))
        cod_lote = parse_int(pick_first(rec, "codLote", "lote", "numLote"), default=0) or 0
        parcela = parse_int(pick_first(rec, "parcela", "numParcela"), default=0) or 0

        data_documento = parse_date(pick_first(rec, "dataDocumento", "dataEmissao", "datEmissao"))
        tipo_despesa = clean_upper(pick_first(rec, "tipoDespesa", "descricao", "txtDescricao"))
        nome_fornecedor = clean_upper(pick_first(rec, "nomeFornecedor", "fornecedor", "txtFornecedor"))

        raw_doc = pick_first(rec, "cnpjCpfFornecedor", "cnpjCPF", "txtCNPJCPF")
        sanitized_doc = sanitize_fornecedor_documento(raw_doc)

        valor_documento = parse_float(pick_first(rec, "valorDocumento", "vlrDocumento"), default=0.0) or 0.0
        valor_glosa = parse_float(pick_first(rec, "valorGlosa", "vlrGlosa"), default=0.0) or 0.0
        valor_liquido_raw = parse_float(pick_first(rec, "valorLiquido", "vlrLiquido"))
        valor_liquido = (
            valor_liquido_raw
            if valor_liquido_raw is not None
            else round(valor_documento - valor_glosa, 2)
        )

        url_documento = clean_str(pick_first(rec, "urlDocumento"))
        source_mode = clean_str(rec.get("_bronze_source_mode")) or "unknown"

        sk_despesa_hash = _compute_despesa_hash(
            id_deputado=id_deputado,
            nome_parlamentar=nome_parlamentar,
            ano=ano,
            mes=mes,
            cod_documento=cod_documento,
            num_documento=num_documento,
            parcela=parcela,
            tipo_despesa=tipo_despesa,
            documento_fornecedor_key=sanitized_doc.documento_key,
            valor_documento=valor_documento,
            valor_liquido=valor_liquido,
            cod_lote=cod_lote,
        )

        # Prioriza Bulk sobre REST quando houver sobreposição do mesmo lançamento, pois Bulk traz partido/UF/legislatura.
        source_priorities.append(0 if source_mode == "bulk" else 1)
        rows.append(
            {
                "sk_despesa_hash": sk_despesa_hash,
                "id_deputado": id_deputado,
                "id_legislatura": id_legislatura,
                "nome_parlamentar": nome_parlamentar,
                "sigla_partido": sigla_partido,
                "sigla_uf": sigla_uf,
                "ano": ano,
                "mes": mes,
                "data_documento": data_documento,
                "cod_documento": cod_documento,
                "num_documento": num_documento,
                "tipo_documento": tipo_documento,
                "cod_lote": cod_lote,
                "parcela": parcela,
                "tipo_despesa": tipo_despesa,
                "nome_fornecedor": nome_fornecedor,
                "documento_fornecedor_key": sanitized_doc.documento_key,
                "documento_fornecedor_mascarado": sanitized_doc.documento_mascarado,
                "tipo_pessoa_fornecedor": sanitized_doc.tipo_pessoa,
                "valor_documento": valor_documento,
                "valor_glosa": valor_glosa,
                "valor_liquido": valor_liquido,
                "url_documento": url_documento,
                "is_estorno": valor_liquido < 0,
                "has_glosa": valor_glosa > 0,
                "has_documento_fiscal": cod_documento > 0,
                "is_lideranca_partidaria": id_deputado is None,
                "source_mode": source_mode,
                "silver_processed_at": now,
            }
        )

    if not rows:
        empty_df = pl.DataFrame(schema=DESPESAS_CEAP_SCHEMA)
        return empty_df, {
            "duplicates_removed": 0,
            "total_valor_liquido_brl": 0.0,
            "estornos_count": 0,
            "glosas_count": 0,
            "pf_masked_count": 0,
            "lideranca_count": 0,
        }

    df = pl.DataFrame(rows, schema=DESPESAS_CEAP_SCHEMA).with_columns(
        pl.Series("_source_priority", source_priorities, dtype=pl.Int8)
    )
    before = df.height
    df = (
        df.sort(["_source_priority", "ano", "mes", "sk_despesa_hash"])
        .unique(subset=["sk_despesa_hash"], keep="first", maintain_order=True)
        .drop("_source_priority")
    )
    duplicates_removed = before - df.height

    metrics = {
        "duplicates_removed": duplicates_removed,
        "total_valor_liquido_brl": round(float(df["valor_liquido"].sum()), 2),
        "estornos_count": int(df.filter(pl.col("is_estorno")).height),
        "glosas_count": int(df.filter(pl.col("has_glosa")).height),
        "pf_masked_count": int(df.filter(pl.col("tipo_pessoa_fornecedor") == "PF").height),
        "lideranca_count": int(df.filter(pl.col("is_lideranca_partidaria")).height),
    }
    return df, metrics
