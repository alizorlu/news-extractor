import json
from collections import Counter
from datetime import date
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import institutions
from app.banks import campaigns
from app.banks.campaigns import campaign_detail, campaign_listing, period
from app.banks.catalog import BANKS, CAMPAIGNS
from app.banks.news import bank_detail, bank_listing
from app.config import Settings
from app.fetcher import FetchResult
from app.main import create_app


def test_directories_and_response_models():
    with TestClient(create_app(Settings(api_key="test"))) as client:
        paths = client.get("/openapi.json").json()["paths"]
        for prefix, catalog, model in [("/bankalar", BANKS, "BankNews"), ("/kampanya/bankalar", CAMPAIGNS, "CampaignList")]:
            assert client.get(prefix).status_code == 401
            data = client.get(prefix + "/", headers={"X-API-Key": "test"}, follow_redirects=False).json()
            if catalog is CAMPAIGNS:
                all_sources = client.get("/kampanya", headers={"X-API-Key": "test"}).json()
                assert [r for r in all_sources["items"] if r["endpoint"].startswith(prefix + "/")] == data["items"]
                for slug in catalog:
                    assert f"/kampanya/{slug}" not in paths
                    assert client.get(f"/kampanya/{slug}").status_code == 404
            assert data["count"] == (2 if prefix == "/bankalar" else 7)
            assert {row["slug"] for row in data["items"]} == set(catalog)
            for row in data["items"]:
                path = row["endpoint"]
                assert path == prefix + "/" + row["slug"]
                assert client.get(path).status_code == 401
                schema = paths[path]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
                assert schema["$ref"].endswith("/" + model)


def test_ziraat_separate_sources_and_cache(monkeypatch):
    press, announcements = BANKS["ziraat"].sources
    links = "".join(f'<li><a class="pdf" href="/{i}.pdf">0{i}.12.2026 - Bülten {i}</a></li>' for i in [1, 3, 2])
    news = "".join(f'<div class="list-box-item"><a href="/n{i}"><span class="title">Duyuru {i}</span></a></div>'
                   for i in [1, 2, 3])
    listings = {
        press: f'<ul class="list-document">{links}</ul>',
        announcements: f'<div class="tab-content">{news}</div><div class="tab-content">{news}</div>',
        CAMPAIGNS["ziraat"].sources[0]: 'var campaignstrue = {items:[{"ID":1,"Title":"Kart","Url":"/kart",'
                                        '"EndDate":"2026-12-31T23:55:00"}]};',
    }

    async def fetch(url, **kwargs):
        page = '<div class="ms-rtestate-field" id="test_RichHtmlField"><p>Ödeme 20 Aralık 2026</p></div>'
        return FetchResult(listings.get(url, page), url, 200)

    download = AsyncMock(return_value=b"%PDF-")
    monkeypatch.setattr(institutions, "fetch_html", fetch)
    monkeypatch.setattr(institutions, "download", download)
    monkeypatch.setattr(institutions, "pdf_text", AsyncMock(return_value="Bülten metni"))
    with TestClient(create_app(Settings())) as client:
        data = client.get("/bankalar/ziraat").json()
        assert data["count"] == 4
        assert client.get("/bankalar/ziraat").json() == data
        campaign = client.get("/kampanya/bankalar/ziraat").json()["items"][0]
    assert download.await_count == 2
    assert Counter(item["sourceUrl"] for item in data["items"]) == {press: 2, announcements: 2}
    assert [r["title"] for r in data["items"]] == ["Bülten 3", "Bülten 2", "Duyuru 1", "Duyuru 2"]
    assert data["items"][0]["content"] == "Bülten metni" and data["items"][2]["publishDate"] is None
    assert campaign["startDate"] is None and campaign["endDate"] == "2026-12-31"


def test_halkbank_article():
    source = BANKS["halkbank"].sources[0]
    page = """<div class="teaser teaser--announcement-list"><div class="cmp-teaser__pretitle">24.12.2026</div>
        <h2><a href="/duyuru">Haber</a></h2></div>"""
    card, = bank_listing("halkbank", source, page)
    detail = """<div class="cmp-text">Çerezler</div><div class="container--subpage">
        <img class="cmp-image__image" data-src="/resim.jpg"><div class="text text--w100">
        <div class="cmp-text"><p>Metin</p></div></div></div>"""
    item = bank_detail("halkbank", card, detail)
    assert item.publishDate == date(2026, 12, 24)
    assert item.content == "Metin" and item.image == "https://www.halkbank.com.tr/resim.jpg"


@pytest.mark.parametrize("value", [
    "01.12.2026 - 31.12.2026", "1/12/2026 – 31/12/2026", "01-12-2026 - 31-12-2026",
    "1 Aralık 2026 — 31 Aralık 2026", "1 Aralık – 31 Aralık 2026", "1 - 31 Aralık 2026",
    "Kampanya başlangıç tarihi 01.12.2026’dır.",
])
def test_validity_dates(value):
    end = date(2026, 12, 31)
    assert period(value, end) == (date(2026, 12, 1), end)


def test_unrelated_dates_are_not_campaign_start_dates():
    end = date(2026, 12, 31)
    assert period("Kampanya 31 Aralık 2026 tarihine kadar geçerlidir.", end) == (None, end)
    assert period("Kuponu 01.01.2027 - 15.01.2027 arasında kullanın.", end) == (None, end)
    assert period("2026-27 Sonbahar koleksiyonu", None) == (None, None)


def test_vakifbank_merges_before_limiting(monkeypatch):
    commercial, personal = CAMPAIGNS["vakifbank"].sources

    async def feed(url, settings, mime):
        days = [1, 2, 3, 8] if url == commercial else [3, 5, 7]
        return json.dumps({"data": [{"title": str(i), "link": f"/{i}", "lastDate": "31 Aralık 2026"}
                                    for i in days]}).encode()

    async def fetch(url, **kwargs):
        day = url.rsplit("/", 1)[1]
        return FetchResult(f'<div class="subpage-banner white"><div class="searchContent">'
                           f'{day}.12.2026 - 31.12.2026</div></div>', url, 200)

    monkeypatch.setattr(campaigns, "download", feed)
    mock = AsyncMock(side_effect=fetch)
    monkeypatch.setattr(institutions, "fetch_html", mock)
    with TestClient(create_app(Settings())) as client:
        result = client.get("/kampanya/bankalar/vakifbank").json()
    assert mock.await_count == 6
    assert result["count"] == 3 and [r["title"] for r in result["items"]] == ["8", "7", "5"]
    assert [r["sourceUrl"] for r in result["items"]] == [commercial, personal, personal]


def test_ziraat_active_and_dinamik():
    rows = [{"ID": i, "Title": f"Kampanya {i}", "Url": f"/{i}", "EndDate": "2026-12-31T23:59:00"}
            for i in [1, 3, 2]]
    for slug, name in [("ziraat", "campaignstrue"), ("ziraatdinamik", "campaigns")]:
        page = 'var campaignsfalse = {items:[]}; var ' + name + ' = {categories:[], items:' + json.dumps(rows) + '};'
        cards = campaign_listing(slug, CAMPAIGNS[slug].sources[0], page)
        assert [c.title for c in cards[:2]] == ["Kampanya 3", "Kampanya 2"]
    detail = """<div class="border-box__right"><span>8.12.2026 - 31.12.2026</span></div>
        <div class="ms-rtestate-field" id="x_RichHtmlField">Koşullar</div>"""
    assert campaign_detail("ziraatdinamik", cards[0], detail).startDate == date(2026, 12, 8)


def test_participation_banks():
    zk = """<div class="campaign-item-wrapper"><a class="item-title" href="/test">Haber</a>
        <img data-src="/test.jpg"><span class="campaign-date">31.12.2026</span></div>"""
    vk = json.dumps({"items": [{"link": "test", "title": "Haber", "image": "/test.jpg"}]}).encode()
    for slug, listing, detail in [
        ("ziraatkatilim", zk, '<span class="campaign-date">07-12-2026 - 31-12-2026</span>'
         '<div class="body-content">Koşullar</div>'),
        ("vakifkatilim", vk, '<div class="hero-content"><div class="text-color-primary">'
         '7 Aralık 2026 - 31 Aralık 2026</div></div><section id="kampanya-sartlari">'
         '<div class="mask-area">Koşullar</div></section>'),
    ]:
        card, = campaign_listing(slug, CAMPAIGNS[slug].sources[0], listing)
        item = campaign_detail(slug, card, detail)
        assert item.startDate == date(2026, 12, 7) and item.endDate == date(2026, 12, 31)
        assert item.content == "Koşullar" and item.image.endswith("/test.jpg")


def test_emlak_conflicting_dates():
    listing = """<a class="camp-cell" href="/bireysel/test"><h2>Kart</h2>
        <div class="camp-cell__date">Son Tarih 31 Aralık 2026</div></a>"""
    card, = campaign_listing("emlakkatilim", CAMPAIGNS["emlakkatilim"].sources[0], listing)
    detail = '<main><div class="pd-rich">Kampanya, 31.12.2028 tarihine kadar geçerlidir.</div></main>'
    item = campaign_detail("emlakkatilim", card, detail)
    assert item.url.endswith("/tr/bireysel/test") and item.startDate is None
    assert item.endDate == date(2028, 12, 31) and item.listedEndDate == date(2026, 12, 31)


def test_alternatif_post_and_same_origin(monkeypatch):
    rows = [{"title": "Kart", "slug": link, "status": True, "startDate": "1 Aralık 2026", "endDate": "31 Aralık 2026"}
            for link in ["/kart", "//outside.example/page", "http://www.alternatifbank.com.tr/kart"]]
    feed = AsyncMock(return_value=json.dumps({"data": {"list": rows}}).encode())
    monkeypatch.setattr(campaigns, "download", feed)
    detail = '<div class="notes-grid">Koşullar</div>' * 2
    monkeypatch.setattr(institutions, "fetch_html", AsyncMock(return_value=FetchResult(detail, "/kart", 200)))
    settings = Settings()
    with TestClient(create_app(settings)) as client:
        data = client.get("/kampanya/bankalar/alternatifbank").json()
    feed.assert_awaited_once_with(CAMPAIGNS["alternatifbank"].sources[0], settings, "application/json",
                                  payload={"page": 1, "pageSize": 200, "status": True, "type": "", "sector": ""})
    assert data["count"] == 1 and data["items"][0]["content"] == "Koşullar"
    assert data["items"][0]["startDate"] == "2026-12-01" and "listedEndDate" not in data["items"][0]
