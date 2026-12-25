"""Validated environment settings, read once at application startup."""

import os
from dataclasses import dataclass


def _number(name: str, default: float, low: float, high: float) -> float:
    try:
        value = float(os.getenv(name, str(default)))
    except ValueError as exc:
        raise ValueError(f"{name} must be a number") from exc
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}")
    return value


def _integer(name: str, default: int, low: int, high: int) -> int:
    value = _number(name, default, low, high)
    if not value.is_integer():
        raise ValueError(f"{name} must be an integer")
    return int(value)


@dataclass(frozen=True)
class Settings:
    api_key: str = ""
    fetch_timeout_seconds: float = 20
    extraction_timeout_seconds: float = 20
    max_html_bytes: int = 5_000_000
    max_baykar_html_bytes: int = 8_000_000
    max_redirects: int = 5
    max_concurrent_requests: int = 4
    max_parser_workers: int = 2
    min_text_chars: int = 200
    min_word_count: int = 40
    user_agent: str = "Brand724NewsExtractor/1.0"

    @classmethod
    def from_env(cls) -> "Settings":
        user_agent = os.getenv("USER_AGENT", "Brand724NewsExtractor/1.0").strip()
        if not user_agent or len(user_agent) > 300 or "\n" in user_agent or "\r" in user_agent:
            raise ValueError("USER_AGENT must be a nonempty single line of at most 300 characters")
        return cls(
            api_key=os.getenv("API_KEY", ""),
            fetch_timeout_seconds=_number("FETCH_TIMEOUT_SECONDS", 20, 1, 120),
            extraction_timeout_seconds=_number("EXTRACTION_TIMEOUT_SECONDS", 20, 1, 120),
            max_html_bytes=_integer("MAX_HTML_BYTES", 5_000_000, 10_000, 20_000_000),
            max_baykar_html_bytes=_integer("MAX_BAYKAR_HTML_BYTES", 8_000_000, 10_000, 20_000_000),
            max_redirects=_integer("MAX_REDIRECTS", 5, 0, 10),
            max_concurrent_requests=_integer("MAX_CONCURRENT_REQUESTS", 4, 1, 32),
            max_parser_workers=_integer("MAX_PARSER_WORKERS", 2, 1, 16),
            min_text_chars=_integer("MIN_TEXT_CHARS", 200, 1, 100_000),
            min_word_count=_integer("MIN_WORD_COUNT", 40, 1, 20_000),
            user_agent=user_agent,
        )
