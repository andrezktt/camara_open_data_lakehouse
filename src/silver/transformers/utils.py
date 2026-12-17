"""Funções utilitárias puras para normalização de tipos, strings, datas e URIs na camada Silver."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from typing import Any

_URI_TAIL_INT_RE = re.compile(r"/(\d+)(?:/)?$")
_MULTISPACE_RE = re.compile(r"\s+")


def pick_first(record: dict[str, Any], *keys: str) -> Any:
    """Retorna o primeiro valor não-nulo e não-vazio encontrado entre aliases de campo."""
    for key in keys:
        value = record.get(key)
        if value is not None and value != "":
            return value
    return None


def clean_str(value: Any) -> str | None:
    """Remove espaços extras e converte strings vazias em None."""
    if value is None:
        return None
    text = _MULTISPACE_RE.sub(" ", str(value)).strip()
    return text or None


def clean_upper(value: Any) -> str | None:
    """Normaliza string para maiúsculas sem espaços redundantes."""
    text = clean_str(value)
    return text.upper() if text is not None else None


def parse_int(value: Any, default: int | None = None) -> int | None:
    """Converte valor numérico/string para int com segurança."""
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    try:
        return int(float(str(value).strip().replace(",", ".")))
    except (ValueError, TypeError):
        return default


def parse_float(value: Any, default: float | None = None) -> float | None:
    """Converte valor monetário/numérico (incluindo formato BR com vírgula) para float."""
    if value is None or value == "":
        return default
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return round(float(value), 2)
    text = str(value).strip()
    if "," in text and "." in text:
        # Formato brasileiro "1.234,56" -> "1234.56"
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return round(float(text), 2)
    except (ValueError, TypeError):
        return default


def parse_date(value: Any) -> date | None:
    """Extrai objeto date a partir de strings ISO (YYYY-MM-DD ou YYYY-MM-DDTHH:MM:SS)."""
    text = clean_str(value)
    if not text or len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def parse_datetime_utc(value: Any) -> datetime | None:
    """Converte timestamps ISO da Câmara para datetime timezone-aware em UTC."""
    text = clean_str(value)
    if not text:
        return None
    normalized = text.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        parsed_date = parse_date(text)
        if parsed_date is None:
            return None
        return datetime(parsed_date.year, parsed_date.month, parsed_date.day, tzinfo=UTC)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def extract_id_from_uri(uri: Any) -> int | None:
    """Extrai o ID inteiro final de uma URI da API da Câmara (ex.: .../deputados/204554)."""
    text = clean_str(uri)
    if not text:
        return None
    match = _URI_TAIL_INT_RE.search(text)
    return int(match.group(1)) if match else None
