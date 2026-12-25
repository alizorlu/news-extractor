import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app import institutions
from app.config import Settings
from app.defense.catalog import DEFENSE
from app.defense.parsers import asfat_detail, parse_asfat, parse_defense_detail, parse_defense_listing
from app.fetcher import FetchError, FetchResult
from app.main import create_app


def test_defense_directory():
    with TestClient(create_app(Settings())) as client:
        items = client.get("/savunmasanayi").json()["items"]
        paths = client.get("/openapi.json").json()["paths"]
    assert {item["slug"] for item in items} == {
        "havelsan", "stm", "mke", "asfat", "fnss", "otokar", "bmc", "nurol", "tei", "alp",
        "tubitaksage", "sarsilmaz", "tisarms", "aspilsan", "baykar",
    }
    assert len({item["sources"][0] for item in items}) == 15
    for item in items:
        assert item["limit"] == item["perSource"] == 2
        assert item["endpoint"] == "/savunmasanayi/" + item["slug"]
        assert item["endpoint"] in paths


@pytest.mark.parametrize("slug", ["havelsan", "stm", "fnss", "nurol"])
def test_dated_cards_and_body(slug):
    page = "".join(f'<a href="/tr/haberler/{day}"><span class="item_date">{day} ARA 2024</span>'
                   '<span class="item_title">Haber</span></a>' for day in (11, 13, 12, 13))
    page += '<a href="https://example.com/x"><span class="item_date">20 ARA 2024</span>' \
            '<span class="item_title">Dış bağlantı</span></a>'
    cards = parse_defense_listing(slug, DEFENSE[slug].sources[0], page)
    assert [c.published.day for c in cards] == [13, 12, 11]
    detail = '<div id="column_1"><p>Metin</p></div><footer><div id="column_2"><p>Alt bilgi</p></div></footer>'
    assert parse_defense_detail(slug, cards[0], detail).content == "Metin"


@pytest.mark.parametrize(("slug", "listing", "detail"), [
    ("bmc", '<a class="box" href="haberler/ornek"><div class="description"><p>Haber</p>'
     '<span>10.08.2024</span></div></a>', '<main><div class="description"><p>Metin</p></div></main>'),
    ("otokar", '<a class="card article-card" href="/haber"><span class="card-date">10.08.2024</span>'
     '<h2>Haber</h2></a>', '<article class="primary-article"><div class="section-desc">Metin</div></article>'),
    ("tei", '<li><a href="/medya/basin-bultenleri/haber"><span class="item-title">Haber</span></a>'
     '<span class="item-date">10.08.2024</span></li>', '<div id="column_1"><p>Metin</p></div>'),
    ("tubitaksage", '<div data-elementor-type="loop-item"><time>10 Ağustos 2024</time>'
     '<h1>Haber</h1><h2><a href="/detay">Devamını okuyun</a></h2></div>',
     '<div class="elementor-widget-theme-post-content">Metin</div>'),
    ("aspilsan", '<article><a class="w-grid-item-anchor" href="/abc"></a><h2>Haber</h2>'
     '<time datetime="2024-08-10">10 Ağustos</time></article>', '<div class="post_content">Metin</div>'),
    ("sarsilmaz", '<li class="grid-item"><a class="card-title" href="/tr/haber/x">Haber</a>'
     '<a class="categories-btn">10.08.2024</a></li>', '<section><div class="last-paragraph"><p>Metin</p></div></section>'),
    ("tisarms", '<div><span>Haber</span><span><p>10.08.2024 Açıklama</p></span>'
     '<a href="/haberler/x">Devamını oku</a></div>', '<section><span><p>Metin</p></span></section>'),
])
def test_templates(slug, listing, detail):
    card, = parse_defense_listing(slug, DEFENSE[slug].sources[0], "<body>" + listing + "</body>")
    if slug == "bmc":
        assert card.url == "https://www.bmc.com.tr/haberler/ornek"
    item = parse_defense_detail(slug, card, detail)
    assert (item.title, str(item.publishDate), item.content) == ("Haber", "2024-08-10", "Metin")


def test_mke_invalid_future_year_and_lazy_image():
    page = "".join(f'<a href="/Haberler/test/{year}"><div class="mkeHaberImg lazyLoad" data-src="/pic.png"></div>'
                   f'<time>13.12.{year}</time><p class="entry-title">Haber</p></a>' for year in (2099, 2023))
    card, = parse_defense_listing("mke", DEFENSE["mke"].sources[0], page)
    assert card.published == datetime(2023, 12, 13)
    assert card.image == "https://www.mke.gov.tr/pic.png"


def test_asfat_feed_and_body_origin():
    row = {"guidCode": "abc", "permaLink": "haber", "title": "Haber", "publishDate": "2024-08-10T14:00:00",
           "summary": "Özet", "content": "https://cdn.asfat.com.tr/newsContent/0/haber.html"}
    rows = [row, dict(row, guidCode="../x"), dict(row, guidCode="def", content="https://example.org/other")]
    valid, other = parse_asfat(json.dumps({"result": rows}).encode())
    assert valid.body_url == row["content"] and other.body_url is None
    assert asfat_detail(valid, b"<p>Metin</p>").content == "Özet\n\nMetin"
    assert asfat_detail(other, b"").contentSource == "listing_summary"


def test_alp_broken_link_requires_title_match(monkeypatch):
    source = DEFENSE["alp"].sources[0]

    async def fetch(url, **kwargs):
        if url == source:
            page = "".join(f'<a class="list-quotes" href="/Haberler/Detay/{i}?tip=2"><h1>Başlık {i}</h1>'
                           f'<span class="cat-name">9/1{i}/2024</span></a>' for i in (2, 4))
        elif url.endswith("?tip=2"):
            raise FetchError("too_many_redirects", "Redirect", 502)
        else:
            page = '<section class="back-white"><div><h2>Başlık 4</h2><p>Doğru haber</p></div></section>'
        return FetchResult(page, url, 200)

    monkeypatch.setattr(institutions, "fetch_html", fetch)
    with TestClient(create_app(Settings())) as client:
        first, second = client.get("/savunmasanayi/alp").json()["items"]
    assert first["content"] == "Doğru haber" and first["url"].endswith("/5?tip=1")
    assert second["contentSource"] == "listing_only" and not second["content"]


def test_baykar_lead_and_regular_card(monkeypatch):
    source = DEFENSE["baykar"].sources[0]

    async def fetch(url, **kwargs):
        if url == source:
            assert kwargs["max_bytes"] == 5_000_000
            page = ('<section><a href="/tr/haberler/lead"><h2>Yeni</h2></a><time datetime="2024-08-11"/></section>'
                    '<a href="/tr/haberler/story"><time datetime="2024-08-10"></time><h2>Önceki</h2></a>')
        else:
            assert kwargs["max_bytes"] == 8_000_000
            page = '<main><div class="type-lead"><p>Metin</p></div></main>'
        return FetchResult(page, url, 200)

    monkeypatch.setattr(institutions, "fetch_html", fetch)
    with TestClient(create_app(Settings())) as client:
        items = client.get("/savunmasanayi/baykar").json()["items"]
    assert [item["title"] for item in items] == ["Yeni", "Önceki"]
