import json
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import holdings, institutions
from app.config import Settings
from app.fetcher import FetchResult
from app.holdings.catalog import HOLDINGS
from app.holdings.feeds import parse_feed
from app.holdings.parsers import parse_holding_detail, parse_holding_listing
from app.main import create_app


def test_directory_and_authentication():
    slugs = {"anadolugrubu", "sabancı", "koc", "yıldız", "borusan", "enka", "kibar", "oyak",
             "tekfen", "alarko", "dogan", "calik", "ronesans", "sanko", "yasar"}
    with TestClient(create_app(Settings(api_key="key"))) as client:
        for path in ("/holdingler", "/holdingler/", "/holdingler/sabanci", "/holdingler/yildiz"):
            assert client.get(path, follow_redirects=False).status_code == 401
        data = client.get("/holdingler/", headers={"X-API-Key": "key"}, follow_redirects=False).json()
        assert data["count"] == 15 and {x["slug"] for x in data["items"]} == slugs
        paths = client.get("/openapi.json").json()["paths"]
        for item in data["items"]:
            assert item["endpoint"] == "/holdingler/" + item["slug"]
            assert item["limit"] == item["perSource"] == 3
            assert paths[item["endpoint"]]["get"]["tags"] == ["Holdingler"]
            assert client.get(item["endpoint"]).status_code == 401


@pytest.mark.parametrize(("slug", "listing", "detail"), [
    ("anadolugrubu", '<div class="card news-list-item"><time datetime="12/12/2026"></time>'
     '<h5>Haber</h5><a href="/n"></a></div>',
     '<section class="news-detail"><div class="basic-white-box">{}</div></section>'),
    ("sabancı", '<div id="press-releases-list"><div class="itemSearchContainer"><div class="date">12 Aralık 2026</div>'
     '<a class="product-item" href="/n" data-name="Haber">Okuyun</a></div></div>',
     '<div class="detail-text">Menü</div><div class="detail-container"><div class="detail-text">'
     '<h2 class="c-blue">Haber</h2>{}<div class="share-detail">Paylaş</div></div></div>'),
    ("yıldız", '<div class="elementor e-loop-item post"><a href="/n">Gör</a>'
     '<div class="elementor-widget-text-editor">12 Aralık 2026</div><div class="buttonText">Haber</div></div>',
     '<div class="elementor-widget-theme-post-content">{}</div>'),
    ("borusan", '<li class="mediaNewsItem"><a href="/n"><p class="mediaNewsItemTitle">Haber</p>'
     '<div class="breadCrumb">Aralık 2026</div></a></li>', '<div class="pageTxt">{}</div>'),
    ("enka", '<a class="card card--news" href="/n"><time datetime="2026-12-12"></time><h3>Haber</h3></a>',
     '<article><div class="entry-content">{}</div></article>'),
    ("kibar", '<ul class="news-list"><li><a href="/n"><time>Aralık 2026</time><h3>Haber</h3></a></li></ul>',
     '<div class="page-description">{}</div>'),
    ("tekfen", '<a class="news-rect__link" href="/n"><span class="news-rect__date">Ara 12, 2026</span>'
     '<h3>Haber</h3></a>', '<div class="news-single__content">{}</div>'),
    ("ronesans", '<section class="news"><a class="box" href="/n"><div class="date"><span>12</span>'
     '<span>Aralık</span><span>2026</span></div><h3>Haber</h3></a></section>',
     '<section class="news-detail"><div class="content">{}</div></section>'),
    ("sanko", '<div class="comp-29-card"><a href="/n"><div class="date">12 Aralık 2026</div><h3>Haber</h3></a></div>',
     '<div class="comp-31-main"><div class="content fadeInUp-scroll">{}</div></div>'),
    ("yasar", '<div class="mediaList"><a href="/n"><div class="date">12 Aralık 2026</div>'
     '<div class="title">Haber</div></a></div>',
     '<div class="leftContainer detailContent"><div class="breadCrumbContainer">Menü</div>'
     '{}<div class="pageCommentFormContainer">Yorum</div></div>'),
])
def test_holding_templates(slug, listing, detail):
    source = HOLDINGS[slug].sources[0]
    page = listing + listing + listing.replace("/n", "https://external.example/n")
    card, = parse_holding_listing(slug, source, f"<body>{page}</body>")
    article = parse_holding_detail(slug, card, detail.format('<p>İçerik</p><script>JS</script><img src="/cover.jpg">'))
    assert article.title == "Haber" and article.content == "İçerik"
    assert article.image.endswith("/cover.jpg")
    assert str(article.publishDate) == ("2026-12" if slug in {"kibar", "borusan"} else "2026-12-12")


def test_yasar_orders_whole_listing_before_limit(monkeypatch):
    source, = HOLDINGS["yasar"].sources
    rows = [f'<a href="/{d}"><div class="date">{d} Aralık 2026</div><div class="title">Haber {d}</div></a>'
            for d in [1, 12, 3, 15, 8]]

    async def fetch(url, **kwargs):
        listing = f'<div class="mediaList">{"".join(rows)}</div>'
        detail = '<div class="leftContainer detailContent">Metin</div>'
        return FetchResult(listing if url == source else detail, url, 200)

    mock = AsyncMock(side_effect=fetch)
    monkeypatch.setattr(institutions, "fetch_html", mock)
    with TestClient(create_app(Settings())) as client:
        data = client.get("/holdingler/yasar").json()
    assert [row["title"] for row in data["items"]] == ["Haber 15", "Haber 12", "Haber 8"]
    assert mock.await_count == 4


def test_oyak_combines_categories_and_converts_to_local_time(monkeypatch):
    first, second = HOLDINGS["oyak"].sources

    async def feed(url, *args):
        days = [10, 14, 12] if url == first else [14, 15, 9]
        rows = [{
            "slug": f"haber-{d}", "baslik": f"Haber {d}", "yayinTarihi": f"2026-12-{d:02}T21:00:00Z",
            "oneCikanGorsel": {"url": "/uploads/photo.jpg"},
            "icerik": [{"__component": "shared.icerik", "icerik": [
                {"type": "paragraph", "children": [{"text": "İlk "}, {"children": [{"text": "cümle."}]}]},
                {"type": "paragraph", "children": [{"text": "Son."}]},
            ]}],
        } for d in days]
        return json.dumps({"data": rows}).encode()

    mock = AsyncMock(side_effect=feed)
    monkeypatch.setattr(holdings, "download", mock)
    with TestClient(create_app(Settings())) as client:
        data = client.get("/holdingler/oyak").json()
        assert client.get("/holdingler/oyak").json() == data
    assert mock.await_count == 2
    assert data["count"] == 3
    assert [r["publishDate"] for r in data["items"]] == ["2026-12-16", "2026-12-15", "2026-12-13"]
    assert [r["sourceUrl"] for r in data["items"]] == [second, first, first]
    assert data["items"][0]["content"] == "İlk cümle.\n\nSon."
    assert data["items"][0]["image"] == "https://prodweb.lg.mncdn.com/cms/uploads/photo.jpg"


def test_koc_embedded_data():
    def page(key, section):
        state = {key: {"Sections": [section]}}
        data = {"props": {"pageProps": {"initialReduxState": state}}}
        return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'

    row = {"ClassName": "Koc.LatestNewsPage", "Title": "<strong>Koç</strong>&nbsp;Haber",
           "ButtonLink": "/haber", "Date": "18.12.2026", "Image": "/img.jpg"}
    listing = page("MediaCenterGetListPageData", {"FolderItems": [{"Folders": [row]}]})
    card, = parse_feed("koc", HOLDINGS["koc"].sources[0], listing)
    article = page("MediaCenterGetNewsDetailPageData",
                   {"ClassName": "Koc.MediaGallery.Bottom", "Description": "<p>İçerik</p>"})
    assert card.title == "Koç Haber" and card.image == "https://www.koc.com.tr/img.jpg"
    assert parse_holding_detail("koc", card, article).content == "İçerik"


@pytest.mark.parametrize(("slug", "key", "row", "body"), [
    ("alarko", "news", {"name": "Başlık", "lastUpdated": "18.12.2026", "url": "/n"},
     '<main><div class="uk-width-5-6@m">İçerik</div></main>'),
    ("dogan", "Items", {"Name": "Başlık", "Date": "18.12.2026", "Url": "/n"},
     '<section class="_secondaryText"><div class="_txt">İçerik<p class="mt-100">Sonraki</p></div></section>'),
    ("calik", "contents", {"url": "/n", "fields": {"title": "Başlık", "date": "18.12.2026",
                                                   "text": "<p>İ&ccedil;erik</p>"}}, None),
])
def test_json_news(slug, key, row, body):
    data = json.dumps({key: [{}, row, dict(row, Url="//external.test/n", url="//external.test/n")]})
    card, = parse_feed(slug, HOLDINGS[slug].sources[0], data.encode())
    assert card.title == "Başlık"
    content = parse_holding_detail(slug, card, body).content if body else card.content
    assert content == "İçerik"


def test_dogan_uses_news_section_as_referer(monkeypatch):
    feed = AsyncMock(return_value=b'{"Items":[{"Name":"Haber","Date":"14.12.2026","Url":"/haber"}]}')
    detail = '<section class="_secondaryText"><div class="_txt"><p>İçerik</p></div></section>'
    monkeypatch.setattr(holdings, "download", feed)
    monkeypatch.setattr(institutions, "fetch_html", AsyncMock(return_value=FetchResult(detail, "/haber", 200)))
    settings = Settings()
    with TestClient(create_app(settings)) as client:
        result = client.get("/holdingler/dogan").json()
    assert result["items"][0]["content"] == "İçerik"
    feed.assert_awaited_once_with(holdings.DOGAN, settings, "application/json", form={"currentPageNumber": "1"},
                                  referer=HOLDINGS["dogan"].sources[0])
