"""Testes unitários do cliente HTTP resiliente (paginação, retries, rate limit e Bulk ZIP/JSON)."""

import io
import json
import zipfile

import httpx
import pytest

from src.bronze.http_client import CamaraHttpClient
from src.common.config import Settings


def _make_settings(max_retries: int = 2) -> Settings:
    return Settings(
        _env_file=None,
        camara_api_base_url="https://dadosabertos.camara.leg.br/api/v2",
        camara_http_max_retries=max_retries,
        camara_http_rate_limit_rps=1000.0,
        camara_http_timeout_seconds=5.0,
    )


@pytest.mark.unit
def test_get_paginated_follows_next_links() -> None:
    """Valida navegação por links[rel='next'] até esgotar as páginas."""
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if "pagina=1" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "dados": [{"id": 1}, {"id": 2}],
                    "links": [
                        {"rel": "self", "href": str(request.url)},
                        {
                            "rel": "next",
                            "href": "https://dadosabertos.camara.leg.br/api/v2/deputados?itens=2&pagina=2",
                        },
                    ],
                },
            )
        return httpx.Response(
            200,
            json={
                "dados": [{"id": 3}],
                "links": [{"rel": "self", "href": str(request.url)}],
            },
        )

    transport = httpx.MockTransport(handler)
    with CamaraHttpClient(settings=_make_settings(), transport=transport, sleep_fn=lambda _: None) as client:
        records = client.get_paginated("/deputados", items_per_page=2)

    assert len(calls) == 2
    assert [r["id"] for r in records] == [1, 2, 3]


@pytest.mark.unit
def test_request_retries_on_429_and_503_respecting_retry_after() -> None:
    """Valida retry automático em 429 (com Retry-After) e 503 até sucesso."""
    attempts = 0
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "1.5"})
        if attempts == 2:
            return httpx.Response(503)
        return httpx.Response(200, json={"dados": [{"id": 57}]})

    transport = httpx.MockTransport(handler)
    with CamaraHttpClient(settings=_make_settings(max_retries=3), transport=transport, sleep_fn=sleeps.append) as client:
        payload = client.get_json("/legislaturas")

    assert attempts == 3
    assert payload["dados"] == [{"id": 57}]
    assert sleeps[0] == pytest.approx(1.5)
    assert len(sleeps) >= 2


@pytest.mark.unit
def test_request_raises_after_exhausting_retries() -> None:
    """Valida propagação de HTTPStatusError após esgotar max_retries."""
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503)

    transport = httpx.MockTransport(handler)
    with (
        CamaraHttpClient(settings=_make_settings(max_retries=2), transport=transport, sleep_fn=lambda _: None) as client,
        pytest.raises(httpx.HTTPStatusError),
    ):
        client.get_json("/legislaturas")

    assert attempts == 3


@pytest.mark.unit
def test_download_json_payload_handles_utf8_bom() -> None:
    """Valida leitura de arquivo Bulk JSON oficial com BOM UTF-8."""
    body = ("\ufeff" + json.dumps({"dados": [{"id": 100, "siglaTipo": "PL"}]})).encode("utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=body)

    transport = httpx.MockTransport(handler)
    with CamaraHttpClient(settings=_make_settings(), transport=transport, sleep_fn=lambda _: None) as client:
        records = client.download_json_payload("https://dadosabertos.camara.leg.br/arquivos/proposicoes/json/proposicoes-2025.json")

    assert records == [{"id": 100, "siglaTipo": "PL"}]


@pytest.mark.unit
def test_download_zip_json_payload_extracts_ceap_zip() -> None:
    """Valida descompressão em memória do arquivo oficial Ano-YYYY.json.zip com BOM UTF-8."""
    buf = io.BytesIO()
    inner_json = ("\ufeff" + json.dumps({"dados": [{"ano": 2025, "mes": 1, "vlrLiquido": 450.25}]})).encode("utf-8")
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("Ano-2025.json", inner_json)
    zip_bytes = buf.getvalue()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=zip_bytes)

    transport = httpx.MockTransport(handler)
    with CamaraHttpClient(settings=_make_settings(), transport=transport, sleep_fn=lambda _: None) as client:
        records = client.download_zip_json_payload("https://www.camara.leg.br/cotas/Ano-2025.json.zip")

    assert len(records) == 1
    assert records[0]["vlrLiquido"] == pytest.approx(450.25)
