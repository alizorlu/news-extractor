"""Pickle-safe entry point for cancellable, isolated parser workers."""

import logging

from app.extraction import ExtractionError, extract_article


def extraction_job(
    html: str, url: str, language: str | None, min_text_chars: int, min_word_count: int,
    announcement: bytes | None = None,
) -> dict:
    # These libraries may log parser details. Keep article/URL data out of server logs.
    for name in ("newspaper", "trafilatura", "htmldate", "tldextract"):
        logging.getLogger(name).setLevel(logging.CRITICAL)
    try:
        result = extract_article(
            html, url, language=language,
            min_text_chars=min_text_chars, min_word_count=min_word_count, announcement=announcement,
        )
    except ExtractionError as exc:
        return {"ok": False, "attempts": exc.attempts, "message": str(exc), "image": exc.image}
    return {"ok": True, "data": result}
