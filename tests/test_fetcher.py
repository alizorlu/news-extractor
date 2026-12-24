import asyncio
import gzip
import json
import socket
import ssl
from unittest.mock import AsyncMock

import pytest
from multidict import CIMultiDict

from app import fetcher


class FakeContent:
    def __init__(self, data, *, delay=0):
        self.data = data
        self.delay = delay

    async def iter_chunked(self, size):
        if self.delay:
            await asyncio.sleep(self.delay)
        for offset in range(0, len(self.data), size):
            yield self.data[offset : offset + size]


class FakeResponse:
    def __init__(self, body=b"<html><body>News</body></html>", status=200, headers=None, delay=0):
        self.status = status
        self.headers = CIMultiDict({"Content-Type": "text/html"} if headers is None else headers)
        self.content = FakeContent(body, delay=delay)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None


def install_responses(monkeypatch, responses):
    """Replace transport only; URL, body, redirects and timeout logic stay real."""
    queue = list(responses)
    seen = []

    class FakeSession:
        def __init__(self, **kwargs):
            self.connector = kwargs["connector"]
            assert kwargs["trust_env"] is False
            assert kwargs["auto_decompress"] is False
            assert isinstance(kwargs["cookie_jar"], fetcher.aiohttp.DummyCookieJar)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            await self.connector.close()

        def get(self, url, **kwargs):
            if url.host == "www.istanbul.gov.tr" and url.scheme == "https":
                context = kwargs.pop("ssl")
                assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
                assert not context.verify_flags & ssl.VERIFY_X509_PARTIAL_CHAIN
            if url.host == "api.sanayi.gov.tr":
                assert kwargs == {"allow_redirects": False, "headers": {"Accept": "application/json"}}
            else:
                assert kwargs == {"allow_redirects": False}
            seen.append(str(url))
            assert queue, "Unexpected second fetch"
            return queue.pop(0)

    monkeypatch.setattr(fetcher.aiohttp, "ClientSession", FakeSession)
    return seen


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/news", "http://10.20.30.40/news", "http://169.254.169.254/latest/meta-data",
        "http://192.168.1.1", "http://100.64.0.1", "http://[::1]", "http://[::ffff:127.0.0.1]",
        "http://[fe80::1]", "http://[ff02::1]", "http://localhost", "http://a.localhost",
    ],
)
def test_private_targets_are_rejected_before_connecting(url):
    with pytest.raises(fetcher.FetchError) as caught:
        asyncio.run(fetcher.fetch_html(url))
    assert caught.value.code == "blocked_address"
    assert caught.value.status_code == 400


@pytest.mark.parametrize(
    "url",
    ["file:///etc/passwd", "ftp://example.com", "https://user:secret@example.com", "http://example.com:8080", "https://example.com/\nnews"],
)
def test_invalid_urls(url):
    with pytest.raises(fetcher.FetchError) as caught:
        asyncio.run(fetcher.fetch_html(url))
    assert caught.value.code == "invalid_url"


def test_dns_answer_mixing_public_and_private_is_rejected():
    async def scenario():
        delegate = AsyncMock()
        delegate.resolve.return_value = [
            {"host": "93.184.216.34"}, {"host": "127.0.0.1"},
        ]
        resolver = fetcher.PublicResolver(delegate)
        with pytest.raises(fetcher.FetchError) as caught:
            await resolver.resolve("example.com", 443, socket.AF_UNSPEC)
        assert caught.value.code == "blocked_address"
        delegate.resolve.assert_awaited_once()
        await resolver.close()

    asyncio.run(scenario())


def test_public_dns_answers_are_returned_without_a_second_resolution():
    async def scenario():
        delegate = AsyncMock()
        answers = [{"host": "93.184.216.34"}, {"host": "2001:4860:4860::8888"}]
        delegate.resolve.return_value = answers
        resolver = fetcher.PublicResolver(delegate)
        assert await resolver.resolve("example.com", 443, socket.AF_UNSPEC) is answers
        delegate.resolve.assert_awaited_once_with("example.com", 443, socket.AF_UNSPEC)
        await resolver.close()

    asyncio.run(scenario())


def test_real_connector_propagates_private_dns_rejection(monkeypatch):
    answer = {
        "hostname": "example.com", "host": "127.0.0.1", "port": 443,
        "family": socket.AF_INET, "proto": socket.IPPROTO_TCP, "flags": 0,
    }
    resolver = AsyncMock(return_value=[answer])
    monkeypatch.setattr(fetcher.ThreadedResolver, "resolve", resolver)
    # Keep the real ClientSession and connector; the socket must never open.
    with pytest.raises(fetcher.FetchError) as caught:
        asyncio.run(fetcher.fetch_html("https://example.com/news", timeout_seconds=1))
    assert caught.value.code == "blocked_address"
    assert caught.value.status_code == 400
    resolver.assert_awaited_once()


def test_fetches_once_and_preserves_turkish_charset(monkeypatch):
    html = '<html><head><meta charset="windows-1254"></head><body>İstanbul, yağış ve güneş.</body></html>'
    seen = install_responses(monkeypatch, [FakeResponse(html.encode("cp1254"))])
    result = asyncio.run(fetcher.fetch_html("https://example.com/news#section"))
    assert result.html == html
    assert result.url == "https://example.com/news"
    assert seen == ["https://example.com/news"]


def test_relative_redirect_preserves_one_final_document(monkeypatch):
    seen = install_responses(monkeypatch, [
        FakeResponse(status=302, headers={"Location": "/news/final"}),
        FakeResponse(b"<html>Final news</html>"),
    ])
    result = asyncio.run(fetcher.fetch_html("https://example.com/news/old"))
    assert result.url == "https://example.com/news/final"
    assert seen == ["https://example.com/news/old", "https://example.com/news/final"]


def test_redirect_to_private_target_never_makes_second_request(monkeypatch):
    seen = install_responses(monkeypatch, [FakeResponse(status=302, headers={"Location": "http://169.254.169.254"})])
    with pytest.raises(fetcher.FetchError) as caught:
        asyncio.run(fetcher.fetch_html("https://example.com/news"))
    assert caught.value.code == "blocked_address"
    assert seen == ["https://example.com/news"]


def test_redirect_budget(monkeypatch):
    seen = install_responses(monkeypatch, [
        FakeResponse(status=302, headers={"Location": "/next"}),
        FakeResponse(status=302, headers={"Location": "/again"}),
    ])
    with pytest.raises(fetcher.FetchError) as caught:
        asyncio.run(fetcher.fetch_html("https://example.com/news", max_redirects=1))
    assert caught.value.code == "too_many_redirects"
    assert len(seen) == 2


@pytest.mark.parametrize("status", [403, 404, 429, 500, 206])
def test_upstream_http_error_retains_status(monkeypatch, status):
    install_responses(monkeypatch, [FakeResponse(status=status)])
    with pytest.raises(fetcher.FetchError) as caught:
        asyncio.run(fetcher.fetch_html("https://example.com/news"))
    assert caught.value.code == "upstream_http_error"
    assert caught.value.upstream_status == status
    assert caught.value.status_code == 502


def test_rejects_non_html_even_if_it_contains_html_text(monkeypatch):
    install_responses(monkeypatch, [FakeResponse(headers={"Content-Type": "application/json"})])
    with pytest.raises(fetcher.FetchError) as caught:
        asyncio.run(fetcher.fetch_html("https://example.com/news"))
    assert caught.value.status_code == 415


def test_accepts_missing_mime_only_for_html(monkeypatch):
    install_responses(monkeypatch, [FakeResponse(b"<!DOCTYPE html><html>News</html>", headers={})])
    result = asyncio.run(fetcher.fetch_html("https://example.com/news"))
    assert result.html.startswith("<!DOCTYPE html>")
    install_responses(monkeypatch, [FakeResponse(b"{\"article\": \"news\"}", headers={})])
    with pytest.raises(fetcher.FetchError) as caught:
        asyncio.run(fetcher.fetch_html("https://example.com/news"))
    assert caught.value.code == "unsupported_content_type"


@pytest.mark.parametrize("compressed", [False, True])
def test_size_limit_is_applied_to_decompressed_content(monkeypatch, compressed):
    body = b"<html>" + b"x" * 5000 + b"</html>"
    headers = {"Content-Type": "text/html"}
    if compressed:
        body = gzip.compress(body)
        headers["Content-Encoding"] = "gzip"
    install_responses(monkeypatch, [FakeResponse(body, headers=headers)])
    with pytest.raises(fetcher.FetchError) as caught:
        asyncio.run(fetcher.fetch_html("https://example.com/news", max_bytes=1024))
    assert caught.value.code == "page_too_large"
    assert caught.value.status_code == 413


def test_gzip_is_decoded_with_one_shared_size_budget(monkeypatch):
    body = gzip.compress(b"<html>") + gzip.compress("Yağmur".encode()) + gzip.compress(b"</html>")
    install_responses(monkeypatch, [FakeResponse(body, headers={"Content-Type": "text/html", "Content-Encoding": "gzip"})])
    assert asyncio.run(fetcher.fetch_html("https://example.com/news")).html == "<html>Yağmur</html>"


def test_total_deadline_covers_streaming_body(monkeypatch):
    install_responses(monkeypatch, [FakeResponse(delay=0.1)])
    with pytest.raises(fetcher.FetchError) as caught:
        asyncio.run(fetcher.fetch_html("https://example.com/news", timeout_seconds=0.01))
    assert caught.value.code == "fetch_timeout"
    assert caught.value.status_code == 504


def test_200_challenge_is_not_reported_as_article_html(monkeypatch):
    install_responses(monkeypatch, [FakeResponse(headers={"Content-Type": "text/html", "cf-mitigated": "challenge"})])
    with pytest.raises(fetcher.FetchError) as caught:
        asyncio.run(fetcher.fetch_html("https://example.com/news"))
    assert caught.value.code == "upstream_blocked"


SANAYI_URL = "https://www.sanayi.gov.tr/medya/haber/bakan-kacir-hasat-2026-programina-katildi"
SANAYI_API = "https://api.sanayi.gov.tr/api/haber/GetHaber?haberId=bakan-kacir-hasat-2026-programina-katildi"
SHELL = b'<html><body><app-root><img class="stb-splash"></app-root></body></html>'
JSON_HEADERS = {"Content-Type": "application/json; charset=utf-8"}


def test_sanayi_shell_fetches_public_record(monkeypatch):
    from app.extraction import extract_article

    data = {
        "hid": SANAYI_URL.split("/")[-1], "title": "Kacır & HASAT 2026", "date": "18.12.2026",
        "img": "files/images/news/kapak.jpg",
        "content": "<p>" + "Sanayi ve Teknoloji Bakanı tarafından yapılan açıklama. " * 8 + "</p>",
    }
    response = FakeResponse(json.dumps(data).encode(), headers=JSON_HEADERS)
    seen = install_responses(monkeypatch, [FakeResponse(SHELL), response])
    page = asyncio.run(fetcher.fetch_html(SANAYI_URL))
    assert seen == [SANAYI_URL, SANAYI_API]
    assert page.url == SANAYI_URL
    result = extract_article(page.html, page.url)
    assert result["title"] == data["title"]
    assert result["publishDate"] == "2026-12-18"
    assert result["image"] == "https://www.sanayi.gov.tr/files/images/news/kapak.jpg"
    assert result["content"].startswith("Sanayi ve Teknoloji")


@pytest.mark.parametrize("response,code", [
    (FakeResponse(status=302, headers={"Location": "https://example.org"}), "upstream_http_error"),
    (FakeResponse(b'{"hid":"different"}', headers=JSON_HEADERS), "invalid_news_data"),
    (FakeResponse(b"bad", headers=JSON_HEADERS), "invalid_news_data"),
    (FakeResponse(b"x" * 101, headers=JSON_HEADERS), "page_too_large"),
    (FakeResponse(), "invalid_news_data"),
])
def test_sanayi_invalid_record(monkeypatch, response, code):
    seen = install_responses(monkeypatch, [FakeResponse(SHELL), response])
    with pytest.raises(fetcher.FetchError) as caught:
        asyncio.run(fetcher.fetch_html(SANAYI_URL, max_bytes=len(SHELL) + 100))
    assert caught.value.code == code
    assert seen == [SANAYI_URL, SANAYI_API]


def test_sanayi_shell_only_on_known_host_and_route(monkeypatch):
    for url in (SANAYI_URL.replace("www.sanayi.gov.tr", "example.org"), "https://sanayi.gov.tr/"):
        seen = install_responses(monkeypatch, [FakeResponse(SHELL)])
        asyncio.run(fetcher.fetch_html(url))
        assert seen == [url]


def test_istanbul_tls_context_scoped_to_current_host(monkeypatch):
    url = "https://www.istanbul.gov.tr/news"
    other = "https://example.org/news"
    seen = install_responses(monkeypatch, [
        FakeResponse(status=302, headers={"Location": other}), FakeResponse(),
    ])
    assert asyncio.run(fetcher.fetch_html(url)).url == other
    assert seen == [url, other]


@pytest.mark.parametrize("path", [
    "https://example.org/kurumlar/sirnak.gov.tr/post.jpg", "/other/image.jpg",
    "/kurumlar/sirnak.gov.tr/file.svg", "/kurumlar/sirnak.gov.tr/../test.jpg",
])
def test_announcement_image_must_be_local(path):
    with pytest.raises(fetcher.FetchError) as exc:
        asyncio.run(fetcher.fetch_announcement_image(
            "https://www.sirnak.gov.tr/test", path, timeout_seconds=2, max_bytes=5000, user_agent="test",
        ))
    assert exc.value.code == "invalid_image"
