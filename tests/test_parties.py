import json
from collections import Counter
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import institutions
from app.config import Settings
from app.fetcher import FetchError, FetchResult
from app.main import create_app
from app.parties.catalog import PARTIES
from app.parties.feeds import parse_feed, saadet_detail
from app.parties.parsers import parse_party_detail, parse_party_listing


def test_party_directory_and_limits():
    limits = {
        "akparti": 3, "chp": 6, "demparti": 5, "mhp": 2, "iyiparti": 2, "yenidenrefahpartisi": 3,
        "devapartisi": 3, "saadet": 3, "zaferpartisi": 2, "tip": 2, "bbp": 2, "hudapar": 2,
        "dp": 3, "dsp": 2, "emekpartisi": 2, "tkp": 4, "anahtarparti": 2,
    }
    with TestClient(create_app(Settings(api_key="key"))) as client:
        assert client.get("/siyasipartiler").status_code == 401
        data = client.get("/siyasipartiler", headers={"X-API-Key": "key"}).json()
        assert data["count"] == len(limits)
        assert {row["slug"]: row["limit"] for row in data["items"]} == limits
        paths = client.get("/openapi.json").json()["paths"]
        for row in data["items"]:
            assert row["endpoint"] == "/siyasipartiler/" + row["slug"]
            assert row["endpoint"] in paths
            assert client.get(row["endpoint"]).status_code == 401
            quotas = row["perSource"]
            assert quotas == ([3, 2] if row["slug"] == "demparti" else row["limit"] // len(row["sources"]))


@pytest.mark.parametrize("slug", ["chp", "demparti"])
def test_source_limits_and_article_order(monkeypatch, slug):
    sources = PARTIES[slug].sources
    details = []

    async def fetch(url, **kwargs):
        if url in sources:
            group = sources.index(url)
            if slug == "chp":
                page = "".join(f'<a class="journal-allnews-news-border" href="/haberler/{group}-{d}">'
                               f'<p class="date effect">{d}.12.2026</p><h4>Başlık</h4></a>' for d in (8, 10, 9))
            else:
                page = "".join(f'<div class="box"><div class="box-content-header">'
                               f'<a href="/tr/{group}/{d}">Başlık</a></div></div>' for d in (10, 9, 8, 7))
        else:
            details.append(url)
            if slug == "chp":
                page = '<div class="sub-news-detail-content"><div class="sub-news-detail-content">Metin</div></div>'
            else:
                assert url.endswith("/")
                day = url.rstrip("/").split("/")[-1]
                page = f'<div class="page-content">1 Mayıs 2025 tarihli metin.<strong>{day} Aralık 2026</strong></div>'
        return FetchResult(page, url, 200)

    monkeypatch.setattr(institutions, "fetch_html", fetch)
    with TestClient(create_app(Settings())) as client:
        data = client.get("/siyasipartiler/" + slug).json()
        assert client.get("/siyasipartiler/" + slug).json() == data
    assert len(details) == data["count"] == PARTIES[slug].limit
    quotas = [3, 2] if slug == "demparti" else [2, 2, 2]
    assert Counter(item["sourceUrl"] for item in data["items"]) == dict(zip(sources, quotas))
    days = [int(item["publishDate"].split("-")[-1]) for item in data["items"]]
    assert days == ([10, 10, 9, 9, 8] if slug == "demparti" else [10, 10, 10, 9, 9, 9])
    if slug == "chp":
        assert all(item["content"] == "Metin" for item in data["items"])


@pytest.mark.parametrize(("slug", "listing", "body"), [
    ("mhp", '<a class="mhp_table_link" href="htmldocs/genel_baskan/konusma/15/index.html">'
     '19.12.2026 - Haber</a>', "ana_icerik"),
    ("yenidenrefahpartisi", '<div class="news animate-box"><a class="devam" href="page/haber/10">'
     '<div class="title">Haber</div></a></div>', "detay_kutu"),
    ("zaferpartisi", '<a href="/haberler/abc"><p>Basın · 19 Aralık 2026</p><h3>Haber</h3></a>', "article-body"),
    ("tip", '<a class="parti-card h-100" href="/parti-aciklamalari/abc"><span class="date date-pill">'
     '19 Aralık 2026</span><h3>Haber</h3></a>', "post-content"),
    ("bbp", '<a href="/haber/abc"><span class="card-date">19 Aralık 2026</span><h3>Haber</h3></a>', "details"),
    ("dp", '<div class="inside-box"><div class="in"><a href="/haber/abc">Kısa...</a></div></div>', "haber-d"),
    ("dsp", '<div class="news-single-items-two"><div class="post-date">19.12.2026</div>'
     '<h4><a href="/haber/abc">Haber</a></h4></div>', "blog-list-items"),
    ("emekpartisi", '<article class="cmsms_archive_type"><h3><a href="/abc">Haber</a></h3></article>',
     "cmsms_post_content"),
    ("tkp", '<div class="jnews_category_content_wrapper"><article><h3><a href="/aciklamalar/abc/">Haber</a></h3>'
     '<div class="jeg_meta_date">19 Aralık 2026</div></article></div>', "content-inner"),
])
def test_html_templates(slug, listing, body):
    source = PARTIES[slug].sources[0]
    card, = parse_party_listing(slug, source, "<body>" + listing * 2 + "</body>")
    if slug == "mhp":
        assert card.url == "https://www.mhp.org.tr/htmldocs/genel_baskan/konusma/15/index.html"
    if slug == "yenidenrefahpartisi":
        assert card.url == "https://yenidenrefahpartisi.org.tr/page/haber/10"
    if slug == "tkp":
        assert not parse_party_listing(slug, PARTIES[slug].sources[1], listing)
    detail = f'<div class="{body}"><div class="tarih">19.12.2026</div><h1>Haber</h1><p>Metin</p></div>'
    item = parse_party_detail(slug, card, detail)
    assert (item.title, item.content, str(item.publishDate)) == ("Haber", "Metin", "2026-12-19")


@pytest.mark.parametrize(("slug", "path"), [
    ("akparti", "/haberler/haber-19-12-2026-15-00-00/"), ("iyiparti", "/ornek-haber/"),
    ("devapartisi", "/parti/e-arsiv/ornek-haber"), ("hudapar", "/haberler/ornek-haber"),
])
def test_party_detail_paths_and_extraction(slug, path):
    source = PARTIES[slug].sources[0]
    listing = f'<h3><a href="https://example.net{path}">Dış site</a><a href="{path}">Haber</a></h3>'
    card, = parse_party_listing(slug, source, listing)
    assert card.url.endswith(path)
    detail = (
        '<html><head><meta property="article:published_time" content="2026-12-19"></head>'
        '<body><article><h1>Haber</h1><p>Genel merkezde gerçekleşen toplantının ardından basın açıklaması yapıldı. '
        'Parti temsilcileri, toplantıda alınan kararları ve gelecek dönemde yapılacak çalışmaları paylaştı.</p>'
        '<p>Toplantının sonunda basın mensuplarının soruları yanıtlandı.</p></article></body></html>'
    )
    item = parse_party_detail(slug, card, detail)
    assert str(item.publishDate) == "2026-12-19" and "basın açıklaması" in item.content


def test_bbp_inline_announcement():
    source = PARTIES["bbp"].sources[1]
    page = '<div><img src="/a.jpg"><div class="anc mx-3"><span class="date">12 Aralık 2026</span>' \
           '<span class="title">Başlık</span><div class="content"><p>Duyuru</p></div></div></div>'
    card, = parse_party_listing("bbp", source, page)
    assert card.content == "Duyuru" and card.url == source and card.image == "https://www.bbp.org.tr/a.jpg"


def test_public_feeds():
    rows = [{"link": "https://www.anahtarparti.org/haber/", "date": "2026-12-19T10:00:00",
             "title": {"rendered": "A &amp; B"}, "content": {"rendered": "<p>Metin</p>"},
             "_embedded": {"wp:featuredmedia": [{"source_url": "/pic.jpg"}]}}]
    card, = parse_feed("anahtarparti", PARTIES["anahtarparti"].sources[0], json.dumps(rows).encode())
    assert card.content == "Metin" and card.title == "A & B" and card.image.endswith("/pic.jpg")
    row = {"kod": "duyuru", "baslik": "Başlık", "tarih": 1798023300, "resim": "resim.jpg"}
    data = {"hero": [row], "veri": [row, dict(row, kod="../invalid")]}
    card, = parse_feed("saadet", PARTIES["saadet"].sources[0], json.dumps(data).encode())
    article = saadet_detail(card, b'{"veri":{"haber":{"detay":"&lt;p&gt;Metin&lt;/p&gt;"}}}')
    assert article.content == "Metin" and str(article.publishDate) == "2026-12-23"


def test_party_blocked_source(monkeypatch):
    blocked = FetchError("source_failed", "Unavailable", 502, 403)
    monkeypatch.setattr(institutions, "fetch_html", AsyncMock(side_effect=blocked))
    with TestClient(create_app(Settings())) as client:
        response = client.get("/siyasipartiler/akparti")
    assert response.status_code == 502 and response.json()["detail"]["code"] == "source_blocked"
