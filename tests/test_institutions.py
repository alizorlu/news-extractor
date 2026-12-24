import json
from collections import Counter
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import institutions
from app.config import Settings
from app.fetcher import FetchError, FetchResult
from app.institutions.catalog import CATALOG
from app.institutions.feeds import parse_feed
from app.institutions.parsers import parse_detail, parse_listing
from app.main import create_app


def test_directory_and_routes():
    expected = {
        "iletisimbaskanligi": 5, "cumhurbaskanligi": 5, "tbmm": 10, "afad": 5, "btk": 5,
        "rekabet": 5, "epdk": 5, "rtuk": 9, "kvkk": 9, "anasayasa": 9, "yargitay": 8,
        "danistay": 9, "sayistay": 3, "yok": 6, "osym": 3, "tubitak": 6, "who": 5,
    }
    with TestClient(create_app(Settings(api_key="secret"))) as client:
        assert client.get("/kurumlar").status_code == 401
        data = client.get("/kurumlar", headers={"X-API-Key": "secret"}).json()
        assert data["count"] == 17
        assert {entry["slug"]: entry["limit"] for entry in data["items"]} == expected
        paths = client.get("/openapi.json").json()["paths"]
        for item in data["items"]:
            assert item["endpoint"] == "/kurumlar/" + item["slug"]
            assert paths[item["endpoint"]]["get"]["tags"] == ["Kurumlar"]
            assert client.get(item["endpoint"]).status_code == 401
        assert client.get("/kurumlar/unknown").status_code == 404


@pytest.mark.parametrize(("slug", "listing", "detail"), [
    ("cumhurbaskanligi", '<div id="divContentList"><dl><dt>23.12.2026</dt><dd>{link}</dd></dl></div>',
     '<div id="divContentArea">{body}</div>'),
    ("tbmm", '<a href="/Haber/n"><div class="art">2026-12-23 - 15:06</div><div class="arb">Başlık</div></a>',
     '<div id="haber-detay-aciklama">{body}</div>'),
    ("afad", '<a class="card news-card-horizontal" href="/n"><span class="cardDate">23.12.2026</span>'
     '<h5>Başlık</h5></a>', '<div class="icerik">{body}</div>'),
    ("btk", '<a href="/haberler/n"><h3>Başlık</h3><span>23 Aralık 2026</span></a>',
     '<div class="prose text">{body}</div>'),
    ("rekabet", '<table class="table yantablo1"><tr><td class="tablotitle">Başlık</td>'
     '<td>23.12.2026</td></tr><tr><td>{link}</td></tr></table>', '<div class="yazi01">{body}</div>'),
    ("epdk", '<div class="kategori-satir row"><h2>{link}</h2><div class="pop-tarih">23.12.2026</div></div>',
     '<div class="blok-icerik">{body}<div class="pop-tarih">Sayaç</div></div>'),
    ("rtuk", '<li><h3 class="list-heading">{link}</h3><time>23.12.2026</time></li>',
     '<article><div id="content">{body}</div></article>'),
    ("kvkk", '<div class="news__box"><div class="news__box-meta">{link}<p class="date">23 Aralık 2026, Çarşamba'
     '</p></div></div>', '<div class="news__detail-article">{body}<div class="news__detail-photos">Galeri</div></div>'),
    ("anasayasa", '<a href="/tr/haberler/faaliyetler/n"><p class="date">23 Aralık 2026</p><h6>Başlık</h6></a>',
     '<div class="content-text">{body}</div>'),
    ("yargitay", '<article><div class="article-date-badge"><div>23</div><div>Aralık</div><div>2026</div></div>'
     '<a class="category-full-title-link" href="/n">Başlık</a></article>', '<div class="article-text">{body}</div>'),
    ("sayistay", '<h4><strong>23.12.2026</strong><a href="/duyuru/1">Başlık</a></h4>',
     '<div class="etkinlikVeDuyuru">{body}</div>'),
    ("yok", '<div class="post-item blog-post-item"><h3 class="title">{link}</h3></div>',
     '<div class="post-content">{body}</div><div class="blog-item-meta">Güncelleme Tarihi: 23.12.2026</div>'),
    ("osym", '<a class="duyuru-list-item" href="/n"><div>23 Aralık 2026</div>'
     '<span class="duyuru-list-title">Başlık</span></a>', '<div class="icerikDiv">{body}</div>'),
    ("tubitak", '<div class="views-row"><time datetime="2026-12-23T20:13:00+03:00">23 Ara 2026</time>'
     '<div class="views-field-title">{link}</div></div>', '<div class="field--name-field-icerik">{body}</div>'),
])
def test_html_sources(slug, listing, detail):
    source = CATALOG[slug].sources[0]
    template = listing.format(link='<a href="/n">Başlık</a>')
    cards = parse_listing(slug, source, f"<html><body>{template}{template}</body></html>")
    assert len(cards) == 1
    page = detail.format(body="<p>Bir</p><p>İki</p><script>no()</script><aside>Abone ol</aside>")
    item = parse_detail(slug, cards[0], f"<html><body>{page}</body></html>")
    assert item.title == "Başlık" and item.publishDate.isoformat() == "2026-12-23"
    assert item.content == "Bir\n\nİki"


def test_category_quotas_order_and_cache(monkeypatch):
    sources = CATALOG["tbmm"].sources

    async def fetch(url, **kwargs):
        if url in sources:
            i = sources.index(url)
            page = "".join(
                f'<a href="/Haber/{i}-{n}"><div class="art">2026-12-{20+i} - {n}:00</div>'
                f'<div class="arb">{i}-{n}</div></a>' for n in (11, 13, 12)
            )
        else:
            page = '<div id="haber-detay-ozet">Özet</div><div id="haber-detay-aciklama">Tam metin</div>'
        return FetchResult(page, url, 200)

    download = AsyncMock(side_effect=fetch)
    monkeypatch.setattr(institutions, "fetch_html", download)
    with TestClient(create_app(Settings())) as client:
        result = client.get("/kurumlar/tbmm").json()
        assert result["count"] == 10
        assert Counter(item["sourceUrl"] for item in result["items"]) == {url: 2 for url in sources}
        assert [item["title"] for item in result["items"][:2]] == ["4-13", "4-12"]
        assert result["items"][0]["content"] == "Özet\n\nTam metin"
        assert client.get("/kurumlar/tbmm").json() == result
        assert download.await_count == 15


def test_osym_combined_limit(monkeypatch):
    sources = CATALOG["osym"].sources

    async def fetch(url, **kwargs):
        if url in sources:
            days = (24, 22, 20) if url == sources[0] else (23, 21, 19)
            page = "".join(
                f'<a class="duyuru-list-item" href="/{n}"><div>{n} Aralık 2026</div>'
                f'<span class="duyuru-list-title">{n}</span></a>' for n in days
            )
        else:
            page = '<div class="icerikDiv">Duyuru</div>'
        return FetchResult(page, url, 200)

    monkeypatch.setattr(institutions, "fetch_html", fetch)
    with TestClient(create_app(Settings())) as client:
        data = client.get("/kurumlar/osym").json()
        assert [item["title"] for item in data["items"]] == ["24", "23", "22"]


def test_danistay_partial_feed(monkeypatch):
    async def download(url, settings, mime):
        if "haberler" in url:
            return json.dumps([dict(id=1, baslik="Başlık", haberTarih="22 12 2026", icerik="<p>Metin</p>")]).encode()
        if "guncelKararlar" in url:
            return json.dumps([dict(id=2, dokuman="a.pdf", tarih="23 12 2026", ozet="Özet")]).encode()
        if mime == "application/pdf":
            return b"pdf"
        raise FetchError("unavailable", "private", 502)

    monkeypatch.setattr(institutions, "download", download)
    monkeypatch.setattr(institutions, "pdf_text", AsyncMock(return_value="Karar metni"))
    with TestClient(create_app(Settings())) as client:
        result = client.get("/kurumlar/danistay").json()
        assert [item["content"] for item in result["items"]] == ["Karar metni", "Metin"]


def test_who_news():
    data = {"value": [{"Title": "Update", "ItemDefaultUrl": "/new", "FormatedDate": "23 December 2026"}]}
    card, = parse_feed("who", json.dumps(data).encode())
    result = parse_detail("who", card, '<article class="sf-detail-body-wrapper"><p>Full text</p></article>')
    assert result.url == "https://www.who.int/news/item/new"
    assert result.content == "Full text" and result.publishDate.isoformat() == "2026-12-23"
