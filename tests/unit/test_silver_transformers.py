"""Testes unitários dos transformadores Silver (REST + Bulk, dedup, estornos, LGPD, proposições e votações)."""

from datetime import date

import pytest

from src.silver.reader import select_latest_keys_per_partition
from src.silver.transformers import (
    transform_deputados,
    transform_despesas_ceap,
    transform_proposicoes,
    transform_proposicoes_autores,
    transform_proposicoes_temas,
    transform_votacoes,
    transform_votacoes_votos,
)


@pytest.mark.unit
def test_select_latest_keys_per_partition_picks_newest_snapshot() -> None:
    """Garante seleção apenas do arquivo .json.gz mais recente de cada partição Bronze."""
    keys = [
        "despesas_ceap/source=bulk/ano=2024/run_date=2026-12-16/despesas_ceap_20261216T100000Z.json.gz",
        "despesas_ceap/source=bulk/ano=2025/run_date=2026-12-16/despesas_ceap_20261216T100000Z.json.gz",
        "despesas_ceap/source=bulk/ano=2025/run_date=2026-12-17/despesas_ceap_20261217T215809Z.json.gz",
        "despesas_ceap/source=rest/ano=2025/mes=01/run_date=2026-12-17/despesas_ceap_20261217T215757Z.json.gz",
    ]
    selected_2025 = select_latest_keys_per_partition(keys, years=[2025])
    assert selected_2025 == [
        "despesas_ceap/source=bulk/ano=2025/run_date=2026-12-17/despesas_ceap_20261217T215809Z.json.gz",
        "despesas_ceap/source=rest/ano=2025/mes=01/run_date=2026-12-17/despesas_ceap_20261217T215757Z.json.gz",
    ]


@pytest.mark.unit
def test_transform_despesas_ceap_unifies_rest_and_bulk_and_deduplicates() -> None:
    """Valida normalização unificada REST + Bulk, dedup determinística, estornos, glosas e LGPD."""
    raw_records = [
        # Mesmo lançamento vindo do Bulk e do REST -> deve deduplicar mantendo versão Bulk (com partido/UF)
        {
            "_bronze_source_mode": "bulk",
            "idDeputado": 204554,
            "codigoLegislatura": 57,
            "nomeParlamentar": "Fulano de Tal",
            "siglaPartido": "abc",
            "siglaUF": "sp",
            "ano": 2025,
            "mes": 1,
            "dataEmissao": "2025-01-10T00:00:00",
            "codDocumento": 999111,
            "numero": "NF-123",
            "lote": 55,
            "parcela": 0,
            "descricao": "Combustíveis e Lubrificantes.",
            "fornecedor": "Posto Central Ltda",
            "cnpjCPF": "12.345.678/0001-90",
            "valorDocumento": "350,50",
            "valorGlosa": "10,50",
            "valorLiquido": "340,00",
        },
        {
            "_bronze_source_mode": "rest",
            "_idDeputadoConsultado": 204554,
            "ano": 2025,
            "mes": 1,
            "dataDocumento": "2025-01-10",
            "codDocumento": 999111,
            "numDocumento": "NF-123",
            "codLote": 55,
            "parcela": 0,
            "tipoDespesa": "COMBUSTÍVEIS E LUBRIFICANTES.",
            "nomeFornecedor": "POSTO CENTRAL LTDA",
            "cnpjCpfFornecedor": "12345678000190",
            "valorDocumento": 350.5,
            "valorGlosa": 10.5,
            "valorLiquido": 340.0,
        },
        # Passagem aérea estornada (valorLiquido negativo) com codDocumento = 0
        {
            "_bronze_source_mode": "bulk",
            "idDeputado": 204554,
            "ano": 2025,
            "mes": 1,
            "codDocumento": 0,
            "parcela": 0,
            "descricao": "PASSAGEM AÉREA - RPA",
            "fornecedor": "CIA AEREA",
            "cnpjCPF": "98765432000110",
            "valorDocumento": -500.0,
            "valorGlosa": 0.0,
            "valorLiquido": -500.0,
        },
        # Fornecedor Pessoa Física (CPF deve ser mascarado e hasheado) + Liderança sem idDeputado
        {
            "_bronze_source_mode": "bulk",
            "idDeputado": None,
            "nomeParlamentar": "LIDERANÇA DO ABC",
            "ano": 2025,
            "mes": 2,
            "codDocumento": 888222,
            "parcela": 0,
            "descricao": "LOCAÇÃO DE IMÓVEL",
            "fornecedor": "Maria Proprietaria",
            "cnpjCPF": "123.456.789-01",
            "valorDocumento": 2000.0,
            "valorGlosa": 0.0,
            "valorLiquido": 2000.0,
        },
    ]

    df, metrics = transform_despesas_ceap(raw_records)

    assert df.height == 3
    assert metrics["duplicates_removed"] == 1
    assert metrics["total_valor_liquido_brl"] == pytest.approx(1840.0)
    assert metrics["estornos_count"] == 1
    assert metrics["glosas_count"] == 1
    assert metrics["pf_masked_count"] == 1
    assert metrics["lideranca_count"] == 1

    # Confirma que registro deduplicado preservou metadados do Bulk (partido e UF)
    nf_row = df.filter(df["cod_documento"] == 999111).to_dicts()[0]
    assert nf_row["sigla_partido"] == "ABC"
    assert nf_row["sigla_uf"] == "SP"
    assert nf_row["data_documento"] == date(2025, 1, 10)
    assert nf_row["has_glosa"] is True
    assert nf_row["has_documento_fiscal"] is True

    # Confirma proteção LGPD no fornecedor PF
    pf_row = df.filter(df["tipo_pessoa_fornecedor"] == "PF").to_dicts()[0]
    assert pf_row["documento_fornecedor_key"].startswith("PF_")
    assert pf_row["documento_fornecedor_mascarado"] == "***.456.789-**"
    assert pf_row["is_lideranca_partidaria"] is True


@pytest.mark.unit
def test_transform_deputados_excludes_cpf_and_merges_details() -> None:
    """Valida merge deputados + detalhes sem expor CPF."""
    deps = [{"id": 10, "nome": "Dep A", "siglaPartido": "PT", "siglaUf": "MG", "idLegislatura": 57}]
    dets = [
        {
            "id": 10,
            "cpf": "99988877766",
            "nomeCivil": "Deputado A Completo",
            "sexo": "F",
            "dataNascimento": "1980-05-12",
            "escolaridade": "Superior",
            "ultimoStatus": {"siglaPartido": "PT", "siglaUf": "MG", "situacao": "Exercício"},
        }
    ]
    df, dups = transform_deputados(deps, dets)
    assert df.height == 1
    assert dups == 0
    assert "cpf" not in df.columns
    row = df.to_dicts()[0]
    assert row["has_detalhe_cadastral"] is True
    assert row["sexo"] == "F"
    assert row["situacao"] == "Exercício"


@pytest.mark.unit
def test_transform_proposicoes_and_votacoes() -> None:
    """Valida padronização de proposições, autores, temas, votações e votos."""
    df_prop, _ = transform_proposicoes(
        [
            {"id": 100, "siglaTipo": "PL", "numero": 42, "ano": 2025, "ementa": "Dispõe sobre..."},
            {"id": 101, "siglaTipo": "REQ", "numero": 99, "ano": 2025, "ementa": "Requerimento"},
        ],
        tipos_principais=["PL", "PEC"],
    )
    assert df_prop.height == 2
    assert df_prop.filter(df_prop["id_proposicao"] == 100)["is_tipo_principal"].to_list() == [True]
    assert df_prop.filter(df_prop["id_proposicao"] == 101)["is_tipo_principal"].to_list() == [False]

    df_aut, _ = transform_proposicoes_autores(
        [
            {
                "uriProposicao": "https://dadosabertos.camara.leg.br/api/v2/proposicoes/100",
                "uriAutor": "https://dadosabertos.camara.leg.br/api/v2/deputados/204554",
                "nomeAutor": "Fulano",
                "ordemAssinatura": 1,
            }
        ]
    )
    assert df_aut["id_proposicao"].to_list() == [100]
    assert df_aut["id_deputado_autor"].to_list() == [204554]
    assert df_aut["is_deputado"].to_list() == [True]

    df_tem, _ = transform_proposicoes_temas(
        [{"uriProposicao": "https://dadosabertos.camara.leg.br/api/v2/proposicoes/100", "codTema": 40, "tema": "Economia"}]
    )
    assert df_tem["id_proposicao"].to_list() == [100]

    df_vot, _ = transform_votacoes(
        [{"id": "2025-1", "data": "2025-03-10", "siglaOrgao": "PLEN", "aprovacao": 1, "votosSim": 300}]
    )
    assert df_vot["id_votacao"].to_list() == ["2025-1"]

    df_votos, _ = transform_votacoes_votos(
        [
            {"idVotacao": "2025-1", "voto": "Sim", "deputado_": {"id": 204554, "siglaPartido": "ABC", "siglaUf": "SP"}},
            {"idVotacao": "2025-1", "voto": "Artigo 17", "deputado_": {"id": 204555, "siglaPartido": "XYZ", "siglaUf": "RJ"}},
        ]
    )
    assert df_votos.height == 2
    assert df_votos.filter(df_votos["id_deputado"] == 204554)["is_voto_efetivo"].to_list() == [True]
    assert df_votos.filter(df_votos["id_deputado"] == 204555)["is_voto_efetivo"].to_list() == [False]
