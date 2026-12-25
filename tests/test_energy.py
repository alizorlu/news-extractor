import json
from collections import Counter
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import institutions
from app.config import Settings
from app.energy import fuels, utilities
from app.energy.catalog import ENERGY
from app.fetcher import FetchResult
from app.main import create_app


def test_energy_directory_and_auth():
    with TestClient(create_app(Settings(api_key="key"))) as client:
        assert client.get("/enerji").status_code == 401
        data = client.get("/enerji", headers={"X-API-Key": "key"}).json()
        assert data["count"] == 17
        assert {row["slug"] for row in data["items"]} == {
            "botas", "tpao", "enerjisa", "euas", "teias", "tedas", "epias", "tupras", "petrolofisi",
            "opet", "socar", "aksa", "zorlu", "aydem", "aksadogalgaz", "igdas", "tenmak",
        }
        paths = client.get("/openapi.json").json()["paths"]
        for item in data["items"]:
            slug = item["slug"]
            assert item["endpoint"] == "/enerji/" + slug and item["endpoint"] in paths
            assert client.get(item["endpoint"]).status_code == 401
            assert item["perSource"] == 2
            assert item["limit"] == (4 if slug in {"euas", "teias", "tedas", "igdas", "tenmak"} else 2)
            if slug in {"teias", "tedas"}:
                assert all(url.startswith(f"https://www.{slug}.gov.tr/") for url in item["sources"])


@pytest.mark.parametrize(("slug", "listing", "detail"), [
    ("enerjisa", '<a class="news-card" href="/haber"><h2>Başlık</h2><p class="news-card__date">12 Aralık 2026</p></a>',
     '<article class="news-detail__content"><h1>Başlık</h1><p>Metin</p></article>'),
    ("aksa", '<a class="primary-card" href="/medya-merkezi/bultenler/a"><span class="pc-primary-title">Başlık</span></a>',
     '<div class="list-item"><span>12.12.2026</span></div><div class="editor-content custom">Metin</div>'),
    ("zorlu", '<div class="card p-3"><h5>Başlık</h5><a href="/basin-bultenleri/a">Oku</a></div>',
     '<p class="mt-3">12.12.2026</p><div class="content-parts"><div class="text-start">Metin</div></div>'),
])
def test_utility_pages(slug, listing, detail, monkeypatch):
    async def fetch(url, **kwargs):
        page = listing if url == ENERGY[slug].sources[0] else detail
        return FetchResult(page, url, 200)

    monkeypatch.setattr(institutions, "fetch_html", fetch)
    with TestClient(create_app(Settings())) as client:
        item, = client.get("/enerji/" + slug).json()["items"]
    assert (item["title"], item["publishDate"], item["content"]) == ("Başlık", "2026-12-12", "Metin")


def test_igdas_separate_categories_and_image_notices(monkeypatch):
    notices, news = ENERGY["igdas"].sources

    async def fetch(url, **kwargs):
        if url in (notices, news):
            page = "<table><tbody>" + "".join(
                f'<tr><td>{day}.12.2026</td><th><a href="{url}/{day}">Başlık</a></th></tr>'
                for day in (10, 12, 11)
            ) + "</tbody></table>"
        else:
            body = '<img src="/image.png">' if url.startswith(notices) else "<p>Metin</p>"
            page = f'<article><div class="rich-text-content">{body}</div></article>'
        return FetchResult(page, url, 200)

    monkeypatch.setattr(institutions, "fetch_html", fetch)
    with TestClient(create_app(Settings())) as client:
        items = client.get("/enerji/igdas").json()["items"]
    assert Counter(i["sourceUrl"] for i in items) == {notices: 2, news: 2}
    assert [i["publishDate"][-2:] for i in items] == ["12", "12", "11", "11"]
    assert items[0]["contentSource"] == "image_only" and items[0]["image"] == "https://igdas.istanbul/image.png"


def test_aydem_json_filters_invalid_links_and_orders_by_date():
    row = {"link": "/haber/1/test", "baslik": "A &amp; B", "tarih": "2026-12-11 13:15:00", "resim": "img/a.jpg"}
    data = [row, {"link": "/haber//"}, dict(row, link="//other.test/haber/1/test"), dict(row, aktif="0"),
            dict(row, link="/haber/2/test", tarih="2026-12-12 11:00:00")]
    first, second = utilities._aydem(ENERGY["aydem"].sources[0], json.dumps(data).encode())
    assert first.url.endswith("/haber/2/test/") and first.title == "A & B"
    assert second.image == "https://www.aydemenerji.com.tr/img/a.jpg"


def test_aksa_press_only_accepts_known_article_paths():
    aposto = "https://aposto.com/s/695758ed03e04f000719d34f"
    links = (aposto, aposto + "/else", aposto.replace("aposto.com", "example.org"), "/tr/kurumsal/basin-bultenleri/yeni")
    page = "<main>" + "".join(f'<a href="{link}"><p>10.12.2026</p><h2>Başlık</h2></a>' for link in links) + "</main>"
    first, second = utilities._press(ENERGY["aksadogalgaz"].sources[0], page)
    assert first.url == aposto and second.url.endswith("/yeni")
    detail = "<h1>Başlık</h1><div><p>Metin</p></div><div>İlgili haberler</div>"
    assert utilities._detail("aksadogalgaz", first, detail).content == "Metin"


def test_opet_null_dates_in_api(monkeypatch):
    data = {"Items": [{"Title": title, "DetailUrl": f"/basin-bultenleri/{title}"} for title in ("c", "b", "a")]}
    monkeypatch.setattr(fuels, "download", AsyncMock(return_value=json.dumps(data).encode()))
    page = FetchResult('<article class="page-body">Metin</article>', ENERGY["opet"].sources[0], 200)
    monkeypatch.setattr(institutions, "fetch_html", AsyncMock(return_value=page))
    with TestClient(create_app(Settings())) as client:
        items = client.get("/enerji/opet").json()["items"]
    assert [(item["title"], item["publishDate"]) for item in items] == [("c", None), ("b", None)]
