"""Contratos Pydantic da camada Bronze (envelope de auditoria e validação estrutural leve)."""

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SourceMode = Literal["rest", "bulk"]


class BronzeAuditMetadata(BaseModel):
    """Metadados técnicos de auditoria gravados em todo arquivo da camada Bronze."""

    entity: str
    source_mode: SourceMode
    source_url: str
    partition_key: str
    params: dict[str, Any] = Field(default_factory=dict)
    extracted_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    record_count: int = Field(ge=0)
    payload_sha256: str
    schema_version: str = Field(default="1.0")


class BronzeAuditEnvelope(BaseModel):
    """Envelope imutável contendo metadados de auditoria + registros brutos fiéis à origem."""

    metadata: BronzeAuditMetadata
    data: list[dict[str, Any]]


class BronzeWriteResult(BaseModel):
    """Resumo retornado após gravação bem-sucedida de um lote na camada Bronze."""

    bucket: str
    key: str
    uri: str
    entity: str
    source_mode: SourceMode
    partition_key: str
    record_count: int
    compressed_bytes: int
    payload_sha256: str
    extracted_at: datetime


class _FlexibleRawRecord(BaseModel):
    """Modelo base permissivo: preserva 100% dos campos extras vindos da origem."""

    model_config = ConfigDict(extra="allow")


class LegislaturaRaw(_FlexibleRawRecord):
    id: int
    dataInicio: str | None = None
    dataFim: str | None = None


class PartidoRaw(_FlexibleRawRecord):
    id: int
    sigla: str
    nome: str | None = None


class DeputadoRaw(_FlexibleRawRecord):
    id: int
    nome: str


class DeputadoDetalheRaw(_FlexibleRawRecord):
    id: int
    nomeCivil: str | None = None
    ultimoStatus: dict[str, Any] | None = None


class DespesaRestRaw(_FlexibleRawRecord):
    ano: int
    mes: int
    tipoDespesa: str | None = None
    valorLiquido: float | int | str | None = None


class DespesaBulkRaw(_FlexibleRawRecord):
    ano: int | str | None = None
    mes: int | str | None = None
    tipoDespesa: str | None = None
    valorLiquido: float | int | str | None = None
    vlrLiquido: float | int | str | None = None


class ProposicaoBulkRaw(_FlexibleRawRecord):
    id: int | str
    siglaTipo: str | None = None
    ano: int | str | None = None


class ProposicaoAutorBulkRaw(_FlexibleRawRecord):
    idProposicao: int | str | None = None
    uriProposicao: str | None = None


class ProposicaoTemaBulkRaw(_FlexibleRawRecord):
    uriProposicao: str | None = None
    tema: str | None = None


class VotacaoRaw(_FlexibleRawRecord):
    id: str
    data: str | None = None


class VotacaoVotoRaw(_FlexibleRawRecord):
    voto: str | None = None
    tipoVoto: str | None = None


ENTITY_RAW_MODELS: dict[str, type[_FlexibleRawRecord]] = {
    "legislaturas": LegislaturaRaw,
    "partidos": PartidoRaw,
    "deputados": DeputadoRaw,
    "deputados_detalhes": DeputadoDetalheRaw,
    "despesas_ceap_rest": DespesaRestRaw,
    "despesas_ceap_bulk": DespesaBulkRaw,
    "proposicoes": ProposicaoBulkRaw,
    "proposicoes_autores": ProposicaoAutorBulkRaw,
    "proposicoes_temas": ProposicaoTemaBulkRaw,
    "votacoes": VotacaoRaw,
    "votacoes_votos": VotacaoVotoRaw,
}


def validate_sample_contract(
    contract_key: str,
    records: list[dict[str, Any]],
    sample_size: int = 50,
) -> None:
    """Valida uma amostra dos registros brutos contra o contrato mínimo sem mutar o payload.

    Detecta quebras estruturais graves da API/Bulk mantendo fidelidade absoluta dos dados na Bronze.
    """
    model = ENTITY_RAW_MODELS.get(contract_key)
    if model is None or not records:
        return

    for record in records[:sample_size]:
        model.model_validate(record)
