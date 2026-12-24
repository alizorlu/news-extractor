import json
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app import institutions
from app.campaigns.shopping import SHOPPING, a101_detail, a101_listing
from app.config import Settings
from app.fetcher import FetchError, FetchResult
from app.main import create_app


PATH = "/kampanya/alisveris/a101"
KAPIDA, EKSTRA, PATI = SHOPPING["a101"].sources


def test_campaign_directories():
    with TestClient(create_app(Settings(api_key="key"))) as client:
        for path in ("/kampanya", "/kampanya/alisveris", PATH):
            assert client.get(path).status_code == 401
        client.headers["X-API-Key"] = "key"
        shopping = client.get("/kampanya/alisveris").json()
        banks = client.get("/kampanya/bankalar").json()
        assert shopping["count"] == 1 and banks["count"] == 7
        assert client.get("/kampanya/").json()["items"] == banks["items"] + shopping["items"]
        item, = shopping["items"]
        assert item["endpoint"] == PATH and item["sources"] == [KAPIDA, EKSTRA, PATI] and item["limit"] == 3
        assert PATH in client.get("/openapi.json").json()["paths"]


def test_three_newest_across_channels(monkeypatch):
    def card(path):
        return f'<a href="{path}"><img src="/promo.jpg"><h3>Fırsat</h3></a>'

    pages = {
        KAPIDA: card("/kapida/kampanya/2") + card("/kapida/kampanya/2?ref=other"),
        EKSTRA: card("/kampanya/1") + card("/kampanya/5") + card("/kampanya/3") + card("/kampanya/8"),
        PATI: card("/pati/kampanya/6") + card("/kampanya/5#same"),
    }

    async def fetch(url, **kwargs):
        if url in pages:
            return FetchResult(pages[url], url, 200)
        day = url.rsplit("/", 1)[-1]
        page = (f"<main><h1>Fırsat {day}</h1><p>Kampanya Koşulları</p>"
                f"<p>{day}–31 Aralık 2026 tarihleri arasında.</p><h2>Geçerli Ürünler</h2><p>Ürün</p></main>")
        return FetchResult(page, url, 200)

    mock = AsyncMock(side_effect=fetch)
    monkeypatch.setattr(institutions, "fetch_html", mock)
    with TestClient(create_app(Settings())) as client:
        result = client.get(PATH).json()
        assert client.get(PATH).json() == result
    assert mock.await_count == 9
    assert result["count"] == 3
    assert [r["startDate"] for r in result["items"]] == ["2026-12-08", "2026-12-06", "2026-12-05"]
    assert [r["sourceUrl"] for r in result["items"]] == [EKSTRA, PATI, EKSTRA]
    assert all(r["endDate"] == "2026-12-31" and "Ürün" not in r["content"] for r in result["items"])


def test_only_campaign_links_and_explicit_dates():
    page = """<a href="/kampanya/otv"><h3>ÖTV Bilgilendirmesi</h3></a>
        <a href="//other.example/kampanya/x"><h3>Dış kaynak</h3></a>
        <a href="/kapida/kampanya/ilk-alisverisine-ozel-firsat"><h3>İlk Alışverişine Özel Fırsat!</h3></a>"""
    offer, = a101_listing(KAPIDA, page)
    detail = """<main><h1>İlk Alışverişine Özel Fırsat!</h1><p>Kampanya Koşulları</p>
        <p>Kupon kodları 31 Aralık 2026 saat 23:59'a kadar geçerlidir.</p></main>"""
    item = a101_detail(offer, detail)
    assert item.startDate is None and item.endDate.isoformat() == "2026-12-31"
    assert item.url == "https://www.a101.com.tr/kapida/kampanya/ilk-alisverisine-ozel-firsat"


def test_embedded_campaign_dates():
    data = {"props": {"campaigns": [{"title": "Pati", "slug": "kupon", "startDate": "2026-12-01",
                                    "endDate": "2026-12-31", "imageUrl": "/kupon.png"}]}}
    offer, = a101_listing(PATI, f'<script id="__NEXT_DATA__">{json.dumps(data)}</script>')
    assert offer.url == "https://www.a101.com.tr/pati/kampanya/kupon"
    assert offer.image == "https://www.a101.com.tr/kupon.png"
    assert offer.start.isoformat() == "2026-12-01" and offer.end.isoformat() == "2026-12-31"


def test_blocked_sources_are_not_reported_as_empty_success(monkeypatch):
    mock = AsyncMock(side_effect=FetchError("upstream_http_error", "unavailable", 502, 403))
    monkeypatch.setattr(institutions, "fetch_html", mock)
    with TestClient(create_app(Settings())) as client:
        response = client.get(PATH)
    assert mock.await_count == 3
    assert response.status_code == 502 and response.json()["detail"]["code"] == "source_blocked"
