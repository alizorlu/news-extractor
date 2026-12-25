import json
from collections import Counter
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import institutions, municipalities
from app.config import Settings
from app.fetcher import FetchError, FetchResult
from app.main import create_app
from app.municipalities.catalog import MUNICIPALITIES
from app.municipalities.parsers import parse_ibb_feed, parse_municipality_detail, parse_municipality_listing


@pytest.fixture
def client():
    with TestClient(create_app(Settings())) as test_client:
        yield test_client


def test_municipality_directory(client):
    items = client.get("/belediyeler").json()["items"]
    assert {row["slug"]: row["limit"] for row in items} == {
        "istanbulbb": 6, "ankarabb": 4, "izmirbb": 2, "bursabb": 4, "konyabb": 2,
        "adanabb": 2, "sanliurfabb": 2, "gaziantepbb": 4, "kocaelibb": 4,
    }
    paths = client.get("/openapi.json").json()["paths"]
    assert not any(path.startswith("/belediyler/") for path in paths)
    for row in items:
        assert row["endpoint"] == "/belediyeler/" + row["slug"]
        assert row["endpoint"] in paths
        assert row["perSource"] == (3 if row["slug"] == "istanbulbb" else 2)
        assert len(row["sources"]) * row["perSource"] == row["limit"]


def test_ibb_quota_inline_content_and_local_date(client, monkeypatch):
    sources = MUNICIPALITIES["istanbulbb"].sources

    async def download(url, settings, mime):
        assert mime == "application/json"
        group = sources.index(url)
        rows = []
        for day in (11, 14, 12, 13):
            attrs = {
                "publishedAt": f"2026-12-{day}T22:00:00.000Z", "title": "A &amp; B",
                "content": None if group else "<p>Haber</p><script>script</script>",
                "excerpt": "<p>Duyuru</p>",
                "featuredMedia": {"data": None if group else {"attributes": {"url": "/uploads/a.jpg"}}},
            }
            rows.append({"id": group * 100 + day, "attributes": attrs})
        return json.dumps({"data": rows + rows}).encode()

    monkeypatch.setattr(municipalities, "download", download)
    monkeypatch.setattr(institutions, "fetch_html", AsyncMock(side_effect=AssertionError("unexpected detail fetch")))
    items = client.get("/belediyeler/istanbulbb").json()["items"]
    assert Counter(i["sourceUrl"] for i in items) == dict.fromkeys(sources, 3)
    assert [i["publishDate"][-2:] for i in items] == ["15", "15", "14", "14", "13", "13"]
    assert items[0]["title"] == "A & B" and items[0]["content"] == "Haber"
    assert items[0]["url"] == "https://webapi.ibb.istanbul/api/icerikler/14"
    assert items[0]["image"] == "https://webapi.ibb.istanbul/uploads/a.jpg"
    assert items[1]["content"] == "Duyuru" and items[1]["image"] is None


def test_ibb_invalid_rows():
    attrs = {"title": "Başlık", "publishedAt": "2026-12-25T10:30:00Z", "content": "<p>Metin</p>"}
    rows = [None, {}, {"id": "../other", "attributes": attrs}, {"id": 1, "attributes": dict(attrs, content="")}]
    assert not parse_ibb_feed(MUNICIPALITIES["istanbulbb"].sources[0], json.dumps({"data": rows}).encode())


def test_ankara_per_source_limits_and_cache(client, monkeypatch):
    sources = MUNICIPALITIES["ankarabb"].sources
    details = []

    async def fetch(url, **kwargs):
        assert kwargs["max_redirects"] == 0
        if url in sources:
            group = sources.index(url)
            cls = "announcement-list-item circle-animate-light" if group else "news-item"
            heading = '<span class="title">Duyuru</span>' if group else "<strong>Haber</strong>"
            page = "".join(f'<a class="{cls}" href="{url}/{day}"><span>{day} Aralık 2026</span>{heading}</a>'
                           for day in (9, 12, 11))
        else:
            details.append(url)
            page = '<div class="news-body"><p>Metin</p></div>'
        return FetchResult(page, url, 200)

    monkeypatch.setattr(institutions, "fetch_html", fetch)
    data = client.get("/belediyeler/ankarabb").json()
    assert client.get("/belediyeler/ankarabb").json() == data
    assert len(details) == data["count"] == 4
    assert Counter(i["sourceUrl"] for i in data["items"]) == dict.fromkeys(sources, 2)
    assert [i["publishDate"][-2:] for i in data["items"]] == ["12", "12", "11", "11"]


@pytest.mark.parametrize(("slug", "listing", "detail"), [
    ("izmirbb", '<div class="haberler-tab-box"><h3>Başlık</h3><span>22.12.2026</span>'
     '<a class="haber-tabs-detay-git" href="/tr/Haberler/haber/1">Detaya Git</a></div>',
     '<div class="izbel-description-content"><span class="italic-span">Tarih</span>'
     '<div>Metin</div><div>Diğer Haberler</div></div>'),
    ("bursabb", '<a class="arsiv-kart arsiv-pasif" href="/duyuru/1"><span class="arsiv-tarih">22.12.2026</span>'
     '<h2>Başlık</h2></a>', '<div id="icerik"><p>Metin</p></div>'),
    ("adanabb", '<div class="act-side pb-5"><div class="card"><div class="item-time">22 Aralık Sal 2026</div>'
     '<h6><a href="/tr/haber/1">Başlık</a></h6></div></div>',
     '<div class="card news-box"><div class="card-body"><div class="item-time">Tarih</div>Metin</div></div>'),
    ("sanliurfabb", '<div class="cell-sm-4"><a href="/icerik/1/21/haber"><h5>Başlık</h5></a></div>',
     '<div class="icerikler"><div class="section-top-15"><p>Metin</p><div>Eklenme Tarihi: 22.12.2026 10:00</div>'
     '<div>Güncellenme Tarihi: 23.12.2026</div></div></div>'),
    ("gaziantepbb", '<a href="/tr/haberler/1"><span class="badge">GENEL</span>'
     '<span class="badge">22.12.2026</span><h2>Başlık</h2></a>', '<div class="ck-content">Metin</div>'),
    ("kocaelibb", '<a class="title" href="/haber/1.html">Başlık</a>'
     '<a class="card" href="/haber/1.html"><h4>Başlık</h4><p>1 gün önce</p></a>',
     '<div class="content_text">Metin</div><span>Bu içerik <strong>22-12-2026 14:05</strong> eklendi.</span>'),
])
def test_municipality_templates(slug, listing, detail):
    source = MUNICIPALITIES[slug].sources[0]
    external = listing.replace('href="/', 'href="https://example.org/')
    card, = parse_municipality_listing(slug, source, "<body>" + external + listing * 2 + "</body>")
    item = parse_municipality_detail(slug, card, detail)
    assert (item.title, item.content, str(item.publishDate)) == ("Başlık", "Metin", "2026-12-22")


def test_konya_time_order_and_full_text():
    page = "".join(f'<article><a class="news-inner p-0" href="/haber/{hour}"><img alt="Başlık">'
                   f'<div class="news-date">22.12.2026 {hour}:30</div></a></article>' for hour in (10, 15))
    first, second = parse_municipality_listing("konyabb", MUNICIPALITIES["konyabb"].sources[0], page)
    assert first.url.endswith("/15") and second.url.endswith("/10")
    detail = '<div class="post-single-body">Özet</div><hr><div class="post-single-body">Tam metin</div>'
    assert parse_municipality_detail("konyabb", first, detail).content == "Özet\n\nTam metin"


def test_gaziantep_document_notice():
    source = MUNICIPALITIES["gaziantepbb"].sources[1]
    page = ('<table><tbody><tr><td>İmar</td><td>21.12.2026</td><td>'
            '<a href="/tr/basin/duyurular/imar">Detay</a></td></tr></tbody></table>')
    card, = parse_municipality_listing("gaziantepbb", source, page)
    detail = ('<div><div class="ck-content"></div><div><table><tbody><tr><th>Encümen Kararı</th>'
              '<td>21.12.2026</td><td>21.01.2027</td><td>Görüntüle</td></tr></tbody></table></div></div>')
    item = parse_municipality_detail("gaziantepbb", card, detail)
    assert item.title == "İmar" and item.content == "Encümen Kararı — 21.12.2026 — 21.01.2027"


def test_blocked_source(client, monkeypatch):
    fetch = AsyncMock(side_effect=FetchError("upstream_http_error", "Forbidden", 502, 403))
    monkeypatch.setattr(institutions, "fetch_html", fetch)
    response = client.get("/belediyeler/izmirbb")
    assert response.status_code == 502 and response.json()["detail"]["code"] == "source_blocked"
    fetch.assert_awaited_once()
