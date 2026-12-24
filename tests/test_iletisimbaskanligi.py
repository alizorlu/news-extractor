from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import institutions as source
from app.config import Settings
from app.fetcher import FetchError, FetchResult
from app.main import create_app

ENDPOINT = "/kurumlar/iletisimbaskanligi"
SOURCE = "https://www.iletisim.gov.tr/turkce/haberler"


def card(slug, day):
    return f"""<article>
        <img src="/images/{day}.jpg">
        <h2><a href="/turkce/haberler/detay/{slug}">Haber {slug}</a></h2>
        <li class="entry__meta-date">{day} 12 2026</li>
    </article>"""


def test_latest_five(monkeypatch):
    listing = "".join(card(slug, day) for slug, day in [
        ("old", 18), ("a", 24), ("a#top", 24), ("b", 24), ("c", 23), ("d", 22), ("e", 21),
    ])
    listing += card("other", 25).replace('href="/', 'href="https://other.example/')
    detail = """<html><head><meta property="og:image" content="/images/full.jpg"></head>
        <body><article><div id="content_original_tr_TR">
        <p><strong>İlk paragraf.</strong><br><br>İkinci paragraf.</p>
        <aside>Sosyal medyada takip edin.</aside></div></article>
        <article>Başka bir haber</article></body></html>"""

    async def fetch(url, **kwargs):
        assert kwargs["max_redirects"] == 0
        return FetchResult(listing if url == SOURCE else detail, url, 200)

    download = AsyncMock(side_effect=fetch)
    monkeypatch.setattr(source, "fetch_html", download)
    with TestClient(create_app(Settings(api_key="key"))) as client:
        assert client.get(ENDPOINT).status_code == 401
        download.assert_not_awaited()
        response = client.get(ENDPOINT, headers={"X-API-Key": "key"})
    assert response.status_code == 200
    data = response.json()
    assert data["success"] and data["count"] == 5
    assert [item["title"] for item in data["items"]] == [f"Haber {slug}" for slug in "abcde"]
    assert data["items"][0] == {
        "title": "Haber a", "publishDate": "2026-12-24",
        "url": SOURCE + "/detay/a", "image": "https://www.iletisim.gov.tr/images/full.jpg",
        "content": "İlk paragraf.\n\nİkinci paragraf.",
    }
    assert download.await_count == 6


def test_partial_feed_and_thumbnail(monkeypatch):
    async def fetch(url, **kwargs):
        if url.endswith("/a"):
            raise FetchError("fetch_failed", "private", 502)
        body = card("a", 24) + card("b", 23) if url == SOURCE else '<div class="entry__article">Metin</div>'
        return FetchResult(body, url, 200)

    monkeypatch.setattr(source, "fetch_html", fetch)
    with TestClient(create_app(Settings())) as client:
        data = client.get(ENDPOINT).json()
    assert data["count"] == 1
    assert data["items"][0]["image"] == "https://www.iletisim.gov.tr/images/23.jpg"


@pytest.mark.parametrize("status", [502, 504])
def test_failed_feed(monkeypatch, status):
    download = AsyncMock(side_effect=FetchError("failed", "private", status))
    monkeypatch.setattr(source, "fetch_html", download)
    with TestClient(create_app(Settings())) as client:
        response = client.get(ENDPOINT)
    assert response.status_code == status and "private" not in response.text
