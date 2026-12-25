import json

import anyio
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import automotive, institutions
from app.automotive.catalog import AUTOMOTIVE
from app.automotive.parsers import DOGUS_FEED, parse_automotive_listing
from app.config import Settings
from app.fetcher import FetchResult


@pytest.fixture(scope="module")
def client():
    app = FastAPI()
    app.include_router(automotive.router)
    app.state.settings = Settings()
    app.state.request_limiter = anyio.CapacityLimiter(4)
    app.state.parser_limiter = anyio.CapacityLimiter(2)
    app.state.feed_locks = {}
    app.state.feed_cache = {}
    with TestClient(app) as test_client:
        yield test_client


def test_automotive_directory(client):
    items = client.get("/otomotiv").json()["items"]
    paths = client.get("/openapi.json").json()["paths"]
    assert {item["slug"] for item in items} == {
        "fordotosan", "tofas", "oyak-renault", "hyundai", "anadoluisuzu", "karsan", "dogusoto",
    }
    for item in items:
        assert item["perSource"] == item["limit"] == 2
        assert item["endpoint"] == "/otomotiv/" + item["slug"]
        assert item["endpoint"] in paths
        assert item["sources"] == list(AUTOMOTIVE[item["slug"]].sources)


@pytest.mark.parametrize(("slug", "row", "detail"), [
    ("fordotosan", '<a href="/tr/medya/basin-kitleri/{d}"><h3>Haber {d}</h3><p class="date">{d}.12.2025</p></a>',
     '<meta property="og:image" content="https://127.0.0.1/a.jpg"><div class="content-text"><p>Metin</p></div>'),
    ("tofas", '<a href="/basin-bulteni/tofas/{d}"><span>{d} Aralık 2025</span><h3>Haber {d}</h3></a>',
     '<article><div class="text space-y-4"><p>Metin</p></div></article>'),
    ("oyak-renault", '<article><p class="pr__meta"><span>{d} ARALIK 2025</span></p>'
     '<h3><a href="/basin-odasi/{d}">Haber {d}</a></h3></article>',
     '<div class="bd__body"><p>Metin</p></div><aside>Son Bültenler</aside>'),
    ("hyundai", '<tr><td><a href="/tr/tr/hyundai-hakkinda/haber-merkezi/{d}.html">Haber {d}</a></td>'
     '<td>{d}.12.2025</td></tr>', '<main><div class="c-rte--content"><p>Metin</p></div></main>'),
    ("anadoluisuzu", '<li class="newsItem"><h3>Haber {d}</h3><a href="/haber/{d}">Devamı</a></li>',
     '<div class="newsDetail"><span class="date">{d}/12/2025</span><div class="article-content wysiwyg">'
     '<p>Metin</p></div></div>'),
    ("karsan", '<div class="news-list row"><div><div class="date"><span>{d}</span><span>ARA</span>'
     '<span>2025</span></div><h6 class="news-title"><a href="/tr/basin-odasi/guncel-haberler/{d}">'
     'Hab...</a></h6></div></div>', '<section id="news-detail"><div class="read-time-content">'
     '<h2 class="content-title">Haber {d}</h2><div class="news-date">Tarih</div><p>Metin</p></div></section>'),
])
def test_automotive_pages(client, monkeypatch, slug, row, detail):
    source = AUTOMOTIVE[slug].sources[0]
    calls = []

    async def fetch(url, **options):
        assert options["max_redirects"] == 0
        calls.append(url)
        if url == source:
            days = (13, 13, 12, 11) if slug == "anadoluisuzu" else (11, 13, 12, 13)
            page = "<body>" + "".join(row.format(d=d) for d in days) + "</body>"
        else:
            page = detail.format(d=url.rsplit("/", 1)[1]) + "<footer>Alt bilgi</footer>"
        return FetchResult(page, url, 200)

    monkeypatch.setattr(institutions, "fetch_html", fetch)
    items = client.get("/otomotiv/" + slug).json()["items"]
    assert [item["title"] for item in items] == ["Haber 13", "Haber 12"]
    assert [item["publishDate"] for item in items] == ["2025-12-13", "2025-12-12"]
    assert all(item["content"] == "Metin" for item in items)
    assert all(item["image"] is None for item in items)
    assert len(calls) == 3


def test_automotive_rejects_external_and_unrelated_links():
    page = "".join(f'<a href="{href}"><h3>Haber</h3><p class="date">10.08.2025</p></a>' for href in (
        "https://example.org/tr/medya/basin-kitleri/haber", "//127.0.0.1/tr/medya/basin-kitleri/haber",
        "http://www.fordotosan.com.tr/tr/medya/basin-kitleri/haber", "/tr/medya/basin-kitleri/%2E%2E",
        "/tr/medya/basin-kitleri/haber?redirect=elsewhere", "/tr/kurumsal",
    ))
    assert not parse_automotive_listing("fordotosan", AUTOMOTIVE["fordotosan"].sources[0], page)


def test_dogus_feed(client, monkeypatch):
    async def download(url, settings, mime, *, payload):
        assert url == DOGUS_FEED and mime == "application/json"
        assert payload == {"page": 1, "topRow": 12}
        row = {"name": "Haber", "publishedDate": "2025-10-01T00:00:00", "imageUrl": "/Dosyalar/haberler/x.jpg",
               "shortDescription": "<p>Giriş</p>", "description": "<p>Metin<script>ignore()</script></p>"}
        rows = [dict(row, permalink=path) for path in ("https://example.org", "../bad", "ilk", "ilk", "son")]
        rows += [dict(row, permalink="gizli", isActive=False)]
        return json.dumps({"data": {"news": rows}}).encode()

    monkeypatch.setattr(automotive, "download", download)
    first, second = client.get("/otomotiv/dogusoto").json()["items"]
    assert first["url"] == "https://www.dogusoto.com.tr/ilk"
    assert second["url"] == "https://www.dogusoto.com.tr/son"
    assert first["publishDate"] == "2025-10-01"
    assert first["image"] == "https://cdn.dogusoto.com.tr/Dosyalar/haberler/x.jpg"
    assert first["content"] == "Giriş\n\nMetin"
