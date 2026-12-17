"""Regras de governança e privacidade (LGPD) para documentos de fornecedores na camada Silver."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

_NON_DIGITS_RE = re.compile(r"\D+")
_PF_HASH_NAMESPACE = "camara_open_data_lakehouse_lgpd_pf_v1"


@dataclass(frozen=True)
class SanitizedDocument:
    """Documento sanitizado e classificado respeitando a LGPD."""

    documento_key: str
    documento_mascarado: str
    tipo_pessoa: str  # "PJ" | "PF" | "NAO_INFORMADO"


def sanitize_fornecedor_documento(raw_value: str | int | None) -> SanitizedDocument:
    """Normaliza CNPJ/CPF de fornecedor mascarando e hasheando CPFs (LGPD).

    - CNPJ (14 dígitos): mantido aberto (dado público empresarial) e formatado.
    - CPF (11 dígitos): nunca persistido em texto claro; chave determinística PF_<16hex>
      e máscara parcial `***.XXX.XXX-**`.
    - Vazio/inválido/zeros: classificado como `NAO_INFORMADO`.
    """
    if raw_value is None:
        return SanitizedDocument("NAO_INFORMADO", "NAO_INFORMADO", "NAO_INFORMADO")

    digits = _NON_DIGITS_RE.sub("", str(raw_value).strip())
    if not digits or set(digits) == {"0"}:
        return SanitizedDocument("NAO_INFORMADO", "NAO_INFORMADO", "NAO_INFORMADO")

    # Alguns arquivos antigos removem zeros à esquerda de CNPJs (ex.: 13 dígitos) ou CPFs (ex.: 10 dígitos)
    if len(digits) == 14:
        masked = f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"
        return SanitizedDocument(documento_key=digits, documento_mascarado=masked, tipo_pessoa="PJ")

    if len(digits) == 11:
        digest = hashlib.sha256(f"{_PF_HASH_NAMESPACE}:{digits}".encode()).hexdigest()[:16]
        masked = f"***.{digits[3:6]}.{digits[6:9]}-**"
        return SanitizedDocument(
            documento_key=f"PF_{digest}",
            documento_mascarado=masked,
            tipo_pessoa="PF",
        )

    return SanitizedDocument("NAO_INFORMADO", "NAO_INFORMADO", "NAO_INFORMADO")
