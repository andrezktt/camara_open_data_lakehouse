"""Extratores modulares para ingestão da API REST v2 e arquivos Bulk oficiais da Câmara."""

from src.bronze.extractors.despesas import ingest_despesas_bulk, ingest_despesas_rest
from src.bronze.extractors.proposicoes import (
    ingest_proposicoes_autores_bulk,
    ingest_proposicoes_bulk,
    ingest_proposicoes_temas_bulk,
)
from src.bronze.extractors.reference import (
    ingest_deputados,
    ingest_deputados_detalhes,
    ingest_legislaturas,
    ingest_partidos,
)
from src.bronze.extractors.votacoes import (
    ingest_votacoes_bulk,
    ingest_votacoes_rest,
    ingest_votacoes_votos_bulk,
    ingest_votacoes_votos_rest,
)

__all__ = [
    "ingest_deputados",
    "ingest_deputados_detalhes",
    "ingest_despesas_bulk",
    "ingest_despesas_rest",
    "ingest_legislaturas",
    "ingest_partidos",
    "ingest_proposicoes_autores_bulk",
    "ingest_proposicoes_bulk",
    "ingest_proposicoes_temas_bulk",
    "ingest_votacoes_bulk",
    "ingest_votacoes_rest",
    "ingest_votacoes_votos_bulk",
    "ingest_votacoes_votos_rest",
]
