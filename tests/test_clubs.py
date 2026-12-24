import json
from collections import Counter
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import clubs, institutions
from app.clubs.catalog import CLUBS
from app.clubs.parsers import parse_club_detail, parse_club_listing
from app.config import Settings
from app.fetcher import FetchError, FetchResult
from app.main import create_app


def test_club_directory_and_auth():
    expected = {
        "fenerbahce", "besiktas", "trabzonspor", "istanbulbasaksehir", "samsunspor", "konyaspor",
        "goztepespor", "antalyaspor", "eyupspor", "galatasaray", "alanyaspor", "caykurrizespor",
        "gaziantepfutbolkulubu", "sivasspor", "kocaelispor", "genclerbirligi", "amed",
    }
    with TestClient(create_app(Settings(api_key="key"))) as client:
        assert client.get("/kulupler").status_code == 401
        data = client.get("/kulupler", headers={"X-API-Key": "key"}).json()
        assert data["count"] == 17 and {x["slug"] for x in data["items"]} == expected
        paths = client.get("/openapi.json").json()["paths"]
        for item in data["items"]:
            assert item["endpoint"] == "/kulupler/" + item["slug"]
            assert item["limit"] == {"goztepespor": 6, "galatasaray": 10}.get(item["slug"], 5)
            assert paths[item["endpoint"]]["get"]["tags"] == ["Kulüpler"]
            assert client.get(item["endpoint"]).status_code == 401
        assert client.get("/kurumlar/galatasaray").status_code == 404


@pytest.mark.parametrize(("slug", "listing", "body"), [
    ("istanbulbasaksehir", '<div class="card is-border-rounded"><h2>{link}</h2>'
     '<time datetime="22.12.2026 14:20:00">Aralık 22, 2026</time></div>', "content"),
    ("samsunspor", '<article class="news-card"><h2>{link}</h2><time>22 Aralık 2026</time></article>', "article-body"),
    ("konyaspor", '<article class="news-card"><span class="time">22.12.2026 14:20</span>'
     '<h2>{link}</h2></article>', "article-main"),
    ("antalyaspor", '<div class="latest-news-grid"><a href="/n"><span class="news-date">22.12.2026</span>'
     '<h3>Haber</h3></a></div>', "news-article"),
    ("alanyaspor", '<a href="/Haber/n"><time>22.12.2026</time><strong class="head2">Haber</strong></a>', "detail"),
    ("caykurrizespor", '<div class="ng-box"><h4>{link}</h4><ul class="post-meta">'
     '<li>22.12.2026 14:20</li></ul></div>', "post-txt"),
    ("gaziantepfutbolkulubu", '<a class="newsCuff" href="/n"><img alt="Haber"><p>Haber'
     '<span>22 Ara, 2026</span></p></a>', "detail_texts"),
    ("gaziantepfutbolkulubu", '<a class="n_item" href="/n"><img alt="Haber"><ul>'
     '<li>22 Ara, 2026</li></ul></a>', "detail_texts"),
    ("sivasspor", '<a class="manset-buyuk" href="/n"><h3>Haber</h3><time>22 Aralık 2026</time></a>', "yazi-govde"),
    ("sivasspor", '<article class="kart"><h3>{link}</h3><time>22 Aralık 2026</time></article>', "yazi-govde"),
    ("kocaelispor", '<a href="/haber/n"><span>22 Aralık 2026 · 2 dk</span><h3>Haber</h3></a>', "prose-club"),
    ("genclerbirligi", '<a class="kart" href="/n"><h3>Haber</h3><time datetime="2026-12-22T04:00:00Z"/>'
     '</a>', "metin-govde"),
    ("amed", '<a href="/news/n"><span>22 Ara</span><h3>Haber</h3></a>', "prose"),
])
def test_club_templates(slug, listing, body):
    page = listing.format(link='<a href="/haber/n">Haber</a>')
    source = CLUBS[slug].sources[0]
    card, = parse_club_listing(slug, source, f"<body>{page}{page}</body>")
    detail = f"""<span>22 Aralık 2026, 14:20</span><div class="{body}"><p>İlk paragraf.</p>
        <p>İkinci paragraf.</p><div class="social_share">Paylaş</div><script>test()</script></div>"""
    item = parse_club_detail(slug, card, detail)
    assert item.title == "Haber" and item.publishDate.isoformat() == "2026-12-22"
    assert item.content == "İlk paragraf.\n\nİkinci paragraf."


def _club_card(slug, url, day):
    if slug == "goztepespor":
        return f"""<div class="border post-card"><span class="meta-item">{day} Aralık 2026</span>
            <a href="{url}"><h3>Haber</h3></a></div>"""
    return f"""<div class="other_news_block"><a class="title_name" href="{url}">Haber</a>
        <p class="desc clear100">Liste özeti...</p><span class="view_more">{day}.12.2026</span></div>"""


@pytest.mark.parametrize("slug", ["galatasaray", "goztepespor"])
def test_per_category_selection(monkeypatch, slug):
    club = CLUBS[slug]
    attempts = Counter()

    async def fetch(url, **kwargs):
        if url in club.sources:
            attempts[url] += 1
            category = club.sources.index(url)
            if slug == "galatasaray" and category == 2 and attempts[url] == 1:
                return FetchResult('<div id="error_box_2">500 HATA</div>', url, 200)
            page = "".join(_club_card(slug, f"/{category}/{day}", day) for day in (10, 15, 12, 14))
        else:
            css = "single_all_content" if slug == "galatasaray" else "post-content"
            page = f'<div class="{css}">İçerik</div>'
        return FetchResult(page, url, 200)

    monkeypatch.setattr(institutions, "fetch_html", fetch)
    with TestClient(create_app(Settings())) as client:
        data = client.get("/kulupler/" + slug).json()
    assert sum(attempts.values()) == len(club.sources) + (1 if slug == "galatasaray" else 0)
    assert data["count"] == club.limit
    assert Counter(row["sourceUrl"] for row in data["items"]) == {u: club.per_source for u in club.sources}
    assert all(row["publishDate"] >= "2026-12-12" for row in data["items"])


def test_image_only_and_summary_are_explicit():
    gs = CLUBS["galatasaray"].sources[0]
    card, = parse_club_listing("galatasaray", gs, _club_card("galatasaray", "/haber/n", 22))
    result = parse_club_detail("galatasaray", card, '<div id="error_box_2">500 HATA</div>')
    assert result.contentSource == "listing_summary" and result.content == "Liste özeti..."
    ant = CLUBS["antalyaspor"].sources[0]
    listing = """<div class="latest-news-grid"><a href="/haber/1"><img src="/cover.jpg">
        <span class="news-date">22.12.2026</span><h3>Haber</h3></a></div>"""
    card, = parse_club_listing("antalyaspor", ant, listing)
    result = parse_club_detail("antalyaspor", card, '<div class="row news-article"></div>')
    assert result.contentSource == "image_only" and result.content == ""
    assert result.image == "https://www.antalyaspor.com.tr/cover.jpg"


@pytest.mark.parametrize(("slug", "href"), [
    ("fenerbahce", "/haberler/futbol/2026/12/ornek"),
    ("besiktas", "/tr/haber/12345/ornek.html"),
    ("trabzonspor", "/tr/haberler/ornek-22-12-2026"),
])
def test_article_links_and_blocked_source(monkeypatch, slug, href):
    source = CLUBS[slug].sources[0]
    listing = f'<a href="{href}">Haber</a><a href="https://other.example{href}">Başka</a>'
    card, = parse_club_listing(slug, source, listing)
    detail = """<html><head><meta property="article:published_time" content="2026-12-22T09:00:00+03:00">
        <title>Haber</title></head><body><article><h1>Haber</h1>
        <p>Takımımız bugünkü antrenmanını tesislerimizde tamamladı. Çalışmalar yarın devam edecek.</p>
        </article></body></html>"""
    assert "antrenmanını" in parse_club_detail(slug, card, detail).content
    blocked = AsyncMock(side_effect=FetchError("upstream_http_error", "private", 502, 403))
    monkeypatch.setattr(institutions, "fetch_html", blocked)
    with TestClient(create_app(Settings())) as client:
        response = client.get("/kulupler/" + slug)
    blocked.assert_awaited_once()
    assert response.status_code == 502 and response.json()["detail"]["upstreamStatus"] == 403
    assert response.json()["detail"]["code"] == "source_blocked"


def test_eyupspor_json(monkeypatch):
    row = dict(title="Haber", slug="haber-1", cover_image_url="/resim.jpg",
               body_content="<p>Haber metni</p>", published_at="2026-12-22T22:30:00Z")
    feed = AsyncMock(return_value=json.dumps({"data": [row, row]}).encode())
    monkeypatch.setattr(clubs, "download", feed)
    with TestClient(create_app(Settings())) as client:
        result = client.get("/kulupler/eyupspor").json()
    assert result["count"] == 1
    assert result["items"][0] == {
        "title": "Haber", "content": "Haber metni", "publishDate": "2026-12-23",
        "url": "https://www.eyupspor.org.tr/haberler/haber-1", "image": "https://www.eyupspor.org.tr/resim.jpg",
    }
