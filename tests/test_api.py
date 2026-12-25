from pathlib import Path
from unittest.mock import AsyncMock

import anyio
import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import Settings
from app.fetcher import FetchError, FetchResult
from app.runner import extraction_job


URL = "https://example.com/haber/ornek"
HTML = (Path(__file__).parent / "fixtures" / "article_tr.html").read_text(encoding="utf-8")


@pytest.fixture
def client():
    with TestClient(main.create_app(Settings())) as instance:
        yield instance


def test_health_and_swagger_contract(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["extractors"] == {"newspaper4k": "0.9.6", "trafilatura": "2.3.1"}
    schema = client.get("/openapi.json").json()
    assert "/news/extract" in schema["paths"]
    assert "content" in schema["components"]["schemas"]["ExtractResponse"]["properties"]
    assert client.get("/docs").status_code == 200


def test_corporate_directory_lists_only_category_paths(client):
    items = ["/holdingler", "/bankalar", "/kulupler", "/kurumlar", "/siyasipartiler",
             "/savunmasanayi", "/belediyeler", "/enerji", "/otomotiv", "/odalar", "/sendikalar", "/vakiflar"]
    expected = {"success": True, "count": 12, "items": items}
    assert client.get("/nabza-kurumsal").json() == expected
    assert client.get("/nabza-kurumsal/", follow_redirects=False).json() == expected
    for path in items:
        assert client.get(path, follow_redirects=False).status_code == 200


def test_sector_directories_and_aliases():
    with TestClient(main.create_app(Settings(api_key="test"))) as client:
        paths = client.get("/openapi.json").json()["paths"]
        for prefix, count, sources in (("/otomotiv", 7, 7), ("/odalar", 12, 20),
                                       ("/sendikalar", 14, 18), ("/sendika", 14, 18), ("/vakiflar", 10, 12)):
            assert client.get(prefix).status_code == 401
            data = client.get(prefix + "/", headers={"X-API-Key": "test"}, follow_redirects=False).json()
            assert data["count"] == len(data["items"]) == count
            assert sum(len(item["sources"]) for item in data["items"]) == sources
            for item in data["items"]:
                assert item["endpoint"] == prefix + "/" + item["slug"]
                assert item["perSource"] == 2 and item["limit"] == len(item["sources"]) * 2
                assert client.get(item["endpoint"]).status_code == 401
                if prefix != "/sendika":
                    assert item["endpoint"] in paths


def test_corporate_directory_requires_configured_key():
    with TestClient(main.create_app(Settings(api_key="test-only-key"))) as client:
        for path in ("/nabza-kurumsal", "/nabza-kurumsal/"):
            assert client.get(path).status_code == 401
            assert client.get(path, headers={"X-API-Key": "test-only-key"}).status_code == 200
        for path in ("/savunmasanayi", "/belediyeler", "/belediyler/adanabb", "/belediyler/sanliurfabb",
                     "/belediyeler/istanbulbb", "/savunmasanayi/bmc"):
            assert client.get(path).status_code == 401


def test_api_real_worker_extracts_without_a_second_download(client, monkeypatch):
    downloader = AsyncMock(return_value=FetchResult(HTML, URL, 200))
    monkeypatch.setattr(main, "fetch_html", downloader)
    # Real anyio worker process + real extraction libraries + HTTP response model.
    response = client.post("/news/extract", json={"url": URL, "language": "tr"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["success"] is True
    assert result["extractor"] == "newspaper4k"
    assert result["fallbackUsed"] is False
    assert "Haberin son paragrafı bu özgün cümleyle tamamlanıyor." in result["content"]
    assert result["publishDate"] == "2026-10-26T10:30:00+03:00"
    assert result["resolvedUrl"] == URL
    assert result["charCount"] == len(result["content"])
    assert result["durationMs"] >= 0
    downloader.assert_awaited_once()


def test_both_extractors_failing_returns_422(client, monkeypatch):
    downloader = AsyncMock(return_value=FetchResult("<html><body></body></html>", URL, 200))
    monkeypatch.setattr(main, "fetch_html", downloader)
    response = client.post("/news/extract", json={"url": URL})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "extraction_failed"
    assert len(detail["attempts"]) == 2
    assert [a["extractor"] for a in detail["attempts"]] == ["newspaper4k", "trafilatura"]


def test_fallback_response_contract(client, monkeypatch):
    from app import extraction

    monkeypatch.setattr(main, "fetch_html", AsyncMock(return_value=FetchResult(HTML, URL, 200)))
    monkeypatch.setattr(extraction, "_newspaper", lambda *args: {"content": ""})

    async def inline_parse(html, url, language, request):
        # Real Trafilatura with a deterministic primary-parser failure.
        return extraction_job(html, url, language, 200, 40)

    monkeypatch.setattr(main, "parse_in_worker", inline_parse)
    response = client.post("/news/extract", json={"url": URL})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["extractor"] == "trafilatura"
    assert result["fallbackUsed"] is True
    assert result["fallbackReason"] == "empty_content"
    assert [a["status"] for a in result["attempts"]] == ["rejected", "accepted"]


def test_api_key_is_required_when_configured(monkeypatch):
    downloader = AsyncMock()
    monkeypatch.setattr(main, "fetch_html", downloader)
    with TestClient(main.create_app(Settings(api_key="test-only-key"))) as client:
        response = client.post("/news/extract", json={"url": URL})
        assert response.status_code == 401
        assert response.json()["detail"]["code"] == "unauthorized"
        downloader.assert_not_awaited()
        downloader.side_effect = FetchError("fetch_failed", "Cannot fetch.", 502)
        accepted = client.post("/news/extract", json={"url": URL}, headers={"X-API-Key": "test-only-key"})
        assert accepted.status_code == 502
        downloader.assert_awaited_once()


@pytest.mark.parametrize("payload", [
    {}, {"url": "file:///etc/passwd"}, {"url": URL, "language": "turkish"},
    {"url": URL, "unexpected": "field"},
])
def test_invalid_request_never_fetches(client, monkeypatch, payload):
    downloader = AsyncMock()
    monkeypatch.setattr(main, "fetch_html", downloader)
    response = client.post("/news/extract", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_request"
    downloader.assert_not_awaited()


def test_private_target_is_rejected_by_real_fetcher(client):
    response = client.post("/news/extract", json={"url": "http://169.254.169.254/latest/meta-data/"})
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "blocked_address"


def test_fetch_errors_skip_parsers_and_preserve_upstream_status(client, monkeypatch):
    monkeypatch.setattr(main, "fetch_html", AsyncMock(side_effect=FetchError(
        "upstream_http_error", "The site rejected the request.", 502, upstream_status=403,
    )))
    parser = AsyncMock()
    monkeypatch.setattr(main, "parse_in_worker", parser)
    response = client.post("/news/extract", json={"url": URL})
    assert response.status_code == 502
    assert response.json()["detail"]["upstreamStatus"] == 403
    parser.assert_not_awaited()


def test_parser_timeout_has_explicit_504(client, monkeypatch):
    monkeypatch.setattr(main, "fetch_html", AsyncMock(return_value=FetchResult(HTML, URL, 200)))
    monkeypatch.setattr(main, "parse_in_worker", AsyncMock(side_effect=TimeoutError))
    response = client.post("/news/extract", json={"url": URL})
    assert response.status_code == 504
    assert response.json()["detail"]["code"] == "extraction_timeout"


def test_busy_is_bounded_and_does_not_start_a_download(client, monkeypatch):
    class FullLimiter:
        def acquire_nowait(self):
            raise anyio.WouldBlock

    client.app.state.request_limiter = FullLimiter()
    downloader = AsyncMock()
    monkeypatch.setattr(main, "fetch_html", downloader)
    response = client.post("/news/extract", json={"url": URL})
    assert response.status_code == 503
    assert response.headers["Retry-After"] == "2"
    downloader.assert_not_awaited()


def test_settings_validate_before_serving(monkeypatch):
    monkeypatch.setenv("MAX_PARSER_WORKERS", "0")
    with pytest.raises(ValueError, match="MAX_PARSER_WORKERS"):
        Settings.from_env()
