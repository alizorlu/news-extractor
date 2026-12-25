import json
from collections import Counter
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.institutions.parsers import parse_listing
from app.main import create_app
from app.unions import UnionReader, news
from app.unions.catalog import UNIONS


@pytest.mark.parametrize("slug, listing, detail", [
    ("hakis", '<table><tr><td><a href="haberler.php?action=haber_detay&amp;id=1">'
              '<h4>Başlık</h4><small>24 Aralık 2026 17:08</small></a></td></tr></table>',
     '<div class="col-lg-12"><p class="MsoNormal">Başlık</p><p>Metin</p></div>'),
    ("kamusen", '<a class="news-card" href="/haber/test"><h4>Başlık</h4>'
                '<div class="news-footer"><span>24.12.2026</span></div></a>',
     '<article><div class="news-body">Metin</div></article>'),
    ("tisk", '<div class="col-lg-4 mb-50"><a href="duyuru/2/test.html"><h3>Başlık</h3>'
             '<p class="sub">24.12.2026</p></a></div>',
     '<div class="col-lg-8"><h2>Başlık</h2><div>Metin</div></div>'),
    ("tummetal", '<article><h4 class="post_title"><a href="/haber/test">Başlık</a></h4>'
                 '<ul class="post_meta"><li>24.12.2026</li></ul></article>',
     '<article><div class="post_caption"><ul class="post_meta">Tarih</ul><p>Metin</p></div></article>'),
    ("egitimbirsen", '<div class="ebs-news-card"><a href="/haber/test/1"><span>24 Ara 2026</span>'
                     '<span>Başlık</span></a></div>',
     '<div class="mb-8 news-content"><p>Başlık</p><p>Metin</p></div>'),
    ("sagliksen", '<table><tr><td><a href="/haber/1/test">Başlık</a>'
                  '<span><small>24 Aralık 2026, Perşembe</small></span></td></tr></table>',
     '<div class="news-content">Metin</div>'),
])
def test_union_news_templates(slug, listing, detail):
    card, = parse_listing(slug, UNIONS[slug].sources[0], listing, news.LISTINGS[slug])
    result = news._detail(slug, card, detail + "<footer>Diğer haberler</footer>")
    assert result.title == "Başlık" and result.content == "Metin"
    assert result.publishDate.isoformat() == "2026-12-24"


def test_memursen_latest_details_and_shared_cache(monkeypatch):
    source, = UNIONS["memursen"].sources

    async def feed(url, settings, mime):
        if url == source:
            items = [{"baslik": path, "link": path, "tarih": stamp}
                     for path, stamp in [("eski", 100), ("iki", 200), ("bir", 80000), ("../bad", 90000)]]
            return json.dumps({"data": {"items": items}}).encode()
        assert url.startswith("https://memursen.org.tr/api/haber_detay.php?lang=1&haber_id=")
        assert url.split("=")[-1] in {"bir", "iki"}
        return b'{"data":{"item":{"ozet":"Giris","detay":"&lt;p&gt;Tam metin&lt;/p&gt;"}}}'

    download = AsyncMock(side_effect=feed)
    monkeypatch.setattr(news, "download", download)
    with TestClient(create_app(Settings())) as client:
        data = client.get("/sendika/memursen").json()
        assert client.get("/sendikalar/memursen").json() == data
    assert download.await_count == 3
    assert [row["title"] for row in data["items"]] == ["bir", "iki"]
    assert data["items"][0]["publishDate"] == "1970-01-02"
    assert data["items"][0]["content"] == "Giris\n\nTam metin"


def test_kesk_cross_posts_keep_each_quota_without_repeat_downloads(monkeypatch):
    sources = UNIONS["kesk"].sources
    listing = "<main>" + "".join(
        f'<article><p>{day} Aralık 2026</p><h2><a href="/{day}">Haber {day}</a></h2></article>'
        for day in (20, 22, 21)
    ) + "</main>"

    async def fetch(url):
        if url in sources:
            return listing
        return '<article><div class="content-body">İçerik</div></article>'

    load = AsyncMock(side_effect=fetch)
    monkeypatch.setattr(UnionReader, "_html", load)
    with TestClient(create_app(Settings())) as client:
        items = client.get("/sendika/kesk").json()["items"]
    assert Counter(row["sourceUrl"] for row in items) == {source: 2 for source in sources}
    assert [row["title"] for row in items] == ["Haber 22", "Haber 22", "Haber 21", "Haber 21"]
    assert load.await_count == 4
