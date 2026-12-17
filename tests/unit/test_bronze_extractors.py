"""Testes unitários dos extratores Bronze (reference, despesas, proposicoes e votacoes)."""

import io
import json
import zipfile
from typing import Any

import httpx
import pytest

from src.bronze.extractors import (
    ingest_deputados,
    ingest_deputados_detalhes,
    ingest_despesas_bulk,
    ingest_despesas_rest,
    ingest_legislaturas,
    ingest_partidos,
    ingest_proposicoes_autores_bulk,
    ingest_proposicoes_bulk,
    ingest_proposicoes_temas_bulk,
    ingest_votacoes_bulk,
    ingest_votacoes_rest,
    ingest_votacoes_votos_bulk,
    ingest_votacoes_votos_rest,
)
from src.bronze.http_client import CamaraHttpClient
from src.bronze.writer import BronzeWriter
from src.common.config import Settings


class _InMemoryS3Client:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], dict[str, Any]] = {}

    def put_object(self, **kwargs: Any) -> dict[str, Any]:
        self.objects[(kwargs["Bucket"], kwargs["Key"])] = kwargs
        return {"ETag": "mock"}

    def get_object(self, Bucket: str, Key: str) -> dict[str, Any]:
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)]["Body"])}


def _make_settings() -> Settings:
    return Settings(
        _env_file=None,
        camara_http_rate_limit_rps=1000.0,
        camara_http_max_concurrency=2,
        camara_http_max_retries=1,
    )


def _zip_payload(dados: list[dict[str, Any]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("Ano-2025.json", json.dumps({"dados": dados}).encode("utf-8"))
    return buf.getvalue()


@pytest.mark.unit
def test_reference_and_despesas_extractors() -> None:
    """Valida extratores de referência + despesas (REST incremental e Bulk ZIP)."""

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/api/v2/legislaturas" in url:
            return httpx.Response(200, json={"dados": [{"id": 57, "dataInicio": "2023-02-01"}], "links": []})
        if "/api/v2/partidos" in url:
            return httpx.Response(200, json={"dados": [{"id": 1, "sigla": "ABC", "nome": "Partido ABC"}], "links": []})
        if "/api/v2/deputados/101/despesas" in url:
            return httpx.Response(
                200,
                json={
                    "dados": [
                        {"ano": 2025, "mes": 1, "tipoDespesa": "PASSAGEM AÉREA", "valorLiquido": 1200.0},
                    ],
                    "links": [],
                },
            )
        if "/api/v2/deputados/101" in url:
            return httpx.Response(200, json={"dados": {"id": 101, "nomeCivil": "FULANO DE TAL", "ultimoStatus": {"siglaPartido": "ABC"}}})
        if "/api/v2/deputados" in url:
            return httpx.Response(200, json={"dados": [{"id": 101, "nome": "Fulano"}], "links": []})
        if url.endswith("/Ano-2025.json.zip"):
            return httpx.Response(
                200,
                content=_zip_payload([{"ano": 2025, "mes": 1, "vlrLiquido": 350.0, "tipoDespesa": "COMBUSTÍVEL"}]),
            )
        return httpx.Response(404)

    settings = _make_settings()
    s3 = _InMemoryS3Client()
    writer = BronzeWriter(settings=settings, s3_client=s3)

    with CamaraHttpClient(settings=settings, transport=httpx.MockTransport(handler), sleep_fn=lambda _: None) as client:
        leg_res = ingest_legislaturas(client, writer, settings)
        par_res = ingest_partidos(client, writer, settings)
        dep_res, dep_ids = ingest_deputados(client, writer, settings)
        det_res = ingest_deputados_detalhes(client, writer, deputado_ids=dep_ids, settings=settings)
        ceap_rest_res = ingest_despesas_rest(client, writer, year=2025, month=1, deputado_ids=dep_ids, settings=settings)
        ceap_bulk_res = ingest_despesas_bulk(client, writer, year=2025, settings=settings)

    assert leg_res.record_count == 1
    assert par_res.record_count == 1
    assert dep_res.record_count == 1
    assert dep_ids == [101]
    assert det_res.record_count == 1
    assert ceap_rest_res.record_count == 1
    assert ceap_bulk_res.record_count == 1

    # Confirma que o REST de despesas preservou vínculo com o deputado consultado
    rest_env = writer.read_envelope(ceap_rest_res.key)
    assert rest_env.data[0]["_idDeputadoConsultado"] == 101


@pytest.mark.unit
def test_proposicoes_and_votacoes_extractors() -> None:
    """Valida extratores de proposições (Bulk) e votações/votos (Bulk e REST)."""

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "proposicoes-2025.json" in url:
            return httpx.Response(200, json={"dados": [{"id": 5001, "siglaTipo": "PL", "ano": 2025}]})
        if "proposicoesAutores-2025.json" in url:
            return httpx.Response(200, json={"dados": [{"idProposicao": 5001, "idDeputadoAutor": 101}]})
        if "proposicoesTemas-2025.json" in url:
            return httpx.Response(200, json={"dados": [{"uriProposicao": "https://.../5001", "tema": "Economia"}]})
        if "votacoes-2025.json" in url:
            return httpx.Response(200, json={"dados": [{"id": "2025-1", "data": "2025-02-10"}]})
        if "votacoesVotos-2025.json" in url:
            return httpx.Response(200, json={"dados": [{"idVotacao": "2025-1", "voto": "Sim"}]})
        if "/api/v2/votacoes/2025-1/votos" in url:
            return httpx.Response(200, json={"dados": [{"tipoVoto": "Sim", "deputado_": {"id": 101}}]})
        if "/api/v2/votacoes" in url:
            return httpx.Response(200, json={"dados": [{"id": "2025-1", "data": "2025-02-10"}], "links": []})
        return httpx.Response(404)

    settings = _make_settings()
    s3 = _InMemoryS3Client()
    writer = BronzeWriter(settings=settings, s3_client=s3)

    with CamaraHttpClient(settings=settings, transport=httpx.MockTransport(handler), sleep_fn=lambda _: None) as client:
        p1 = ingest_proposicoes_bulk(client, writer, year=2025, settings=settings)
        p2 = ingest_proposicoes_autores_bulk(client, writer, year=2025, settings=settings)
        p3 = ingest_proposicoes_temas_bulk(client, writer, year=2025, settings=settings)
        v1 = ingest_votacoes_bulk(client, writer, year=2025, settings=settings)
        v2 = ingest_votacoes_votos_bulk(client, writer, year=2025, settings=settings)
        v_rest, vot_ids = ingest_votacoes_rest(client, writer, year=2025, month=2, settings=settings)
        vv_rest = ingest_votacoes_votos_rest(client, writer, year=2025, month=2, votacao_ids=vot_ids, settings=settings)

    assert all(r.record_count == 1 for r in (p1, p2, p3, v1, v2, v_rest, vv_rest))
    assert vot_ids == ["2025-1"]
    vv_env = writer.read_envelope(vv_rest.key)
    assert vv_env.data[0]["_idVotacaoConsultada"] == "2025-1"
