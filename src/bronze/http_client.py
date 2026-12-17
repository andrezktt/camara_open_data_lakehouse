"""Cliente HTTP resiliente para a API de Dados Abertos da Câmara (REST v2 e Bulk JSON/ZIP)."""

from __future__ import annotations

import contextlib
import io
import json
import random
import threading
import time
import zipfile
from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin

import httpx

from src.common.config import Settings, get_settings
from src.common.logging import get_logger

logger = get_logger(__name__)

RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


class TokenBucketRateLimiter:
    """Rate limiter thread-safe por intervalo mínimo entre requisições."""

    def __init__(
        self,
        requests_per_second: float,
        sleep_fn: Callable[[float], None] = time.sleep,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self._min_interval = 1.0 / requests_per_second if requests_per_second > 0 else 0.0
        self._sleep_fn = sleep_fn
        self._clock_fn = clock_fn
        self._lock = threading.Lock()
        self._next_allowed = 0.0

    def acquire(self) -> None:
        """Aguarda até o próximo slot disponível respeitando o limite de RPS."""
        if self._min_interval <= 0:
            return

        with self._lock:
            now = self._clock_fn()
            wait_seconds = self._next_allowed - now
            if wait_seconds > 0:
                self._next_allowed += self._min_interval
            else:
                self._next_allowed = now + self._min_interval
                wait_seconds = 0.0

        if wait_seconds > 0:
            self._sleep_fn(wait_seconds)


class CamaraHttpClient:
    """Cliente HTTP síncrono e thread-safe com paginação, rate limit e exponential backoff."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings or get_settings()
        self._sleep_fn = sleep_fn
        self._rate_limiter = TokenBucketRateLimiter(
            requests_per_second=self.settings.camara_http_rate_limit_rps,
            sleep_fn=sleep_fn,
        )
        timeout = httpx.Timeout(
            connect=10.0,
            read=self.settings.camara_http_timeout_seconds,
            write=15.0,
            pool=10.0,
        )
        self._client = httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={
                "Accept": "application/json",
                "User-Agent": "camara-open-data-lakehouse/0.1 (+https://github.com/andrezktt/camara_open_data_lakehouse)",
            },
            transport=transport,
        )

    def __enter__(self) -> CamaraHttpClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        """Fecha o pool de conexões HTTP."""
        self._client.close()

    def build_api_url(self, path: str) -> str:
        """Resolve um caminho relativo da API v2 ou preserva URL absoluta."""
        if path.startswith(("http://", "https://")):
            return path
        base = self.settings.camara_api_base_url.rstrip("/") + "/"
        return urljoin(base, path.lstrip("/"))

    def _compute_backoff(self, attempt: int, retry_after: str | None = None) -> float:
        """Calcula espera com suporte a Retry-After ou exponential backoff + jitter."""
        if retry_after:
            with contextlib.suppress(ValueError):
                parsed = float(retry_after)
                if parsed >= 0:
                    return min(parsed, 60.0)
        base_delay = min(2.0**attempt, 30.0)
        jitter = random.uniform(0.0, 0.5 * base_delay)
        return base_delay + jitter

    def request_raw(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        accept: str | None = None,
    ) -> httpx.Response:
        """Executa GET com rate limit e retries automáticos para erros transitórios."""
        max_retries = self.settings.camara_http_max_retries
        headers = {"Accept": accept} if accept else None
        last_exception: Exception | None = None

        for attempt in range(max_retries + 1):
            self._rate_limiter.acquire()
            try:
                response = self._client.get(url, params=params, headers=headers)
                if response.status_code in RETRYABLE_STATUS_CODES:
                    if attempt == max_retries:
                        response.raise_for_status()
                    wait = self._compute_backoff(attempt, response.headers.get("Retry-After"))
                    logger.warning(
                        "http_retryable_status",
                        url=url,
                        status_code=response.status_code,
                        attempt=attempt + 1,
                        max_retries=max_retries,
                        wait_seconds=round(wait, 2),
                    )
                    self._sleep_fn(wait)
                    continue

                response.raise_for_status()
                return response
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exception = exc
                if attempt == max_retries:
                    logger.error(
                        "http_request_failed_after_retries",
                        url=url,
                        attempts=attempt + 1,
                        error=str(exc),
                    )
                    raise
                wait = self._compute_backoff(attempt)
                logger.warning(
                    "http_transport_retry",
                    url=url,
                    attempt=attempt + 1,
                    max_retries=max_retries,
                    wait_seconds=round(wait, 2),
                    error=str(exc),
                )
                self._sleep_fn(wait)

        if last_exception is not None:
            raise last_exception
        raise RuntimeError(f"Falha inesperada na requisição HTTP para {url}")

    def get_json(self, path_or_url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Executa GET em um endpoint JSON da API v2."""
        url = self.build_api_url(path_or_url)
        response = self.request_raw(url, params=params)
        return json.loads(response.content.decode("utf-8-sig"))

    def get_paginated(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        items_per_page: int = 100,
        max_pages: int = 500,
    ) -> list[dict[str, Any]]:
        """Coleta todas as páginas de um endpoint REST v2 seguindo links[rel='next']."""
        query = dict(params or {})
        query.setdefault("itens", items_per_page)
        query.setdefault("pagina", 1)

        next_url: str | None = self.build_api_url(path)
        current_params: dict[str, Any] | None = query
        visited_urls: set[str] = set()
        records: list[dict[str, Any]] = []
        pages_fetched = 0

        while next_url and pages_fetched < max_pages:
            request_signature = f"{next_url}|{sorted(current_params.items()) if current_params else ''}"
            if request_signature in visited_urls:
                logger.warning("http_pagination_loop_detected", url=next_url, page=pages_fetched)
                break
            visited_urls.add(request_signature)

            payload = self.get_json(next_url, params=current_params)
            page_data = payload.get("dados", [])
            if isinstance(page_data, list):
                records.extend(page_data)
            elif isinstance(page_data, dict):
                records.append(page_data)

            pages_fetched += 1
            links = payload.get("links", [])
            next_link = next(
                (link.get("href") for link in links if isinstance(link, dict) and link.get("rel") == "next"),
                None,
            )

            # Evita continuar se uma página vier vazia ou sem link 'next'
            if not page_data or not next_link:
                break

            next_url = next_link
            current_params = None  # Links 'next' da Câmara já contêm a query string completa

        logger.info(
            "http_paginated_completed",
            path=path,
            pages_fetched=pages_fetched,
            record_count=len(records),
        )
        return records

    @staticmethod
    def _extract_dados_list(raw_text: str, source_url: str) -> list[dict[str, Any]]:
        """Extrai lista de registros de arquivos JSON oficiais da Câmara (tratando BOM e wrapper 'dados')."""
        parsed = json.loads(raw_text)
        if isinstance(parsed, dict) and isinstance(parsed.get("dados"), list):
            return parsed["dados"]
        if isinstance(parsed, list):
            return parsed
        raise ValueError(f"Formato JSON inesperado no arquivo bulk {source_url}: tipo {type(parsed).__name__}")

    def download_json_payload(self, url: str) -> list[dict[str, Any]]:
        """Baixa arquivo JSON oficial (bulk) e retorna a lista de registros brutos."""
        logger.info("bulk_json_download_started", url=url)
        response = self.request_raw(url, accept="application/json, */*")
        records = self._extract_dados_list(response.content.decode("utf-8-sig"), source_url=url)
        logger.info("bulk_json_download_completed", url=url, record_count=len(records))
        return records

    def download_zip_json_payload(self, url: str) -> list[dict[str, Any]]:
        """Baixa arquivo .json.zip oficial (ex.: CEAP Ano-YYYY.json.zip) e extrai os registros."""
        logger.info("bulk_zip_download_started", url=url)
        response = self.request_raw(url, accept="application/zip, application/octet-stream, */*")
        with zipfile.ZipFile(io.BytesIO(response.content)) as zf:
            json_members = [name for name in zf.namelist() if name.lower().endswith(".json")]
            if not json_members:
                raise ValueError(f"Nenhum arquivo .json encontrado dentro do ZIP em {url}")
            with zf.open(json_members[0]) as fh:
                raw_text = fh.read().decode("utf-8-sig")

        records = self._extract_dados_list(raw_text, source_url=url)
        logger.info(
            "bulk_zip_download_completed",
            url=url,
            zip_member=json_members[0],
            record_count=len(records),
        )
        return records
