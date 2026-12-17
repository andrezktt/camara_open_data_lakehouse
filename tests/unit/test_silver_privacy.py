"""Testes unitários de sanitização e privacidade LGPD de documentos de fornecedores."""

import pytest

from src.silver.privacy import sanitize_fornecedor_documento


@pytest.mark.unit
def test_sanitize_cnpj_keeps_public_identifier_and_formats() -> None:
    """CNPJs (14 dígitos) são dados empresariais públicos: mantém chave limpa e máscara CNPJ."""
    res = sanitize_fornecedor_documento("12.345.678/0001-90")
    assert res.tipo_pessoa == "PJ"
    assert res.documento_key == "12345678000190"
    assert res.documento_mascarado == "12.345.678/0001-90"


@pytest.mark.unit
def test_sanitize_cpf_masks_and_hashes_deterministically_for_lgpd() -> None:
    """CPFs (11 dígitos) nunca são persistidos em texto claro e geram hash determinístico."""
    res1 = sanitize_fornecedor_documento("123.456.789-01")
    res2 = sanitize_fornecedor_documento("12345678901")

    assert res1.tipo_pessoa == "PF"
    assert res1.documento_key == res2.documento_key
    assert res1.documento_key.startswith("PF_")
    assert "12345678901" not in res1.documento_key
    assert res1.documento_mascarado == "***.456.789-**"


@pytest.mark.unit
@pytest.mark.parametrize("raw", [None, "", "   ", "00000000000", "00000000000000", "12345"])
def test_sanitize_invalid_or_empty_returns_nao_informado(raw: str | None) -> None:
    """Valores nulos, zerados ou inválidos caem no sentinel NAO_INFORMADO."""
    res = sanitize_fornecedor_documento(raw)
    assert res.tipo_pessoa == "NAO_INFORMADO"
    assert res.documento_key == "NAO_INFORMADO"
    assert res.documento_mascarado == "NAO_INFORMADO"
