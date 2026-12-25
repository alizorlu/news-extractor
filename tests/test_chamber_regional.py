import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import urljoin, urlsplit

import pytest

from app.chambers import regional
from app.chambers.catalog import CHAMBERS
from app.config import Settings
from app.institutions import Reader
from app.institutions.parsers import Card
from app.models import UndatedArticle


class RegionalReader(Reader):
    catalog = CHAMBERS

    async def _parse(self, func, *args):
        return func(*args)

    async def _list(self, source):
        return await regional.list_cards(self, source)

    async def _article(self, card):
        if card.content and card.published or urlsplit(card.url).path.lower().endswith(".pdf"):
            return await super()._article(card)
        return await regional.article(self, card)


def reader_for(slug):
    state = SimpleNamespace(settings=Settings(), parser_limiter=None)
    return RegionalReader(slug, SimpleNamespace(app=SimpleNamespace(state=state)))


ATO = ('<div class="post-list-grid"><a class="{kind}-card" href="{url}">'
       '<div class="text date fw-500">{day} Aralık 2026</div>'
       '<div class="title {kind}-card-title">Başlık</div></a></div>')
ASO_NEWS = ('<div class="row"><img src="/foto.jpg"><div><div class="icon-box-content ">'
            '<h5>Başlık</h5><a href="{url}">Devamı</a></div></div></div>')
ASO_NOTICE = ('<div class="icon-box-content "><h5>Başlık</h5><a href="{url}">Devamı</a>'
              '<span><i class="fa-regular fa-calendar"></i>{day}.12.2026</span></div>')
EBSO_TABLE = ('<table><tr><td data-order="2026-12-{day}">{day} Aralık 2026</td>'
              '<td><a href="{url}">Başlık</a></td></tr></table>')
EBSO_CARD = ('<a href="{url}"><div class="news_card"><img src="/svg/ebso-logo-space.svg">'
             '<div class="date">{day} Aralık</div><div class="newsContent"><span>Başlık</span></div></div></a>')


@pytest.mark.parametrize(("slug", "rows", "detail"), [
    ("ato", [ATO.replace("{kind}", kind) for kind in ("news", "notice")],
     '<meta property="og:image" content="/ato-paylasim-gorseli.jpg">'
     '<div class="subpage-content"><div class="content">{body}</div></div>'),
    ("aso", [ASO_NEWS, ASO_NOTICE],
     '<div class="breadcrumb"></div><span><i></i>2026-12-{day} 00:00:00</span>'
     '<section class="section-content"><div class="container text-justify "><div class="row">'
     '<div class="col-md-12"><p>Başlık</p>{body}</div><div class="col-md-12">Galeri</div></div></div></section>'),
    ("ebso", [EBSO_TABLE, EBSO_CARD, EBSO_CARD],
     '<div class="news_text"><h1>Başlık</h1><div class="news_date"><span>{day}</span>'
     '<span>Aralık</span><span>2026</span></div><div>{body}</div><div>Paylaş</div></div>'),
])
def test_two_per_source_with_same_origin_and_detail_dates(slug, rows, detail):
    reader = reader_for(slug)
    pages = {}
    for index, (source, row) in enumerate(zip(reader.org.sources, rows, strict=True)):
        days = (24, 23, 24, 20) if row in (ASO_NEWS, EBSO_CARD) else (20, 24, 23, 24)
        pages[source] = row.format(url="//other.invalid/post", day=25)
        pages[source] += "".join(row.format(url=f"/post/{index}/{day}", day=day) for day in days)
        for day in (24, 23):
            pages[urljoin(source, f"/post/{index}/{day}")] = detail.format(
                day=day, body="<p>Bir</p><p>İki</p><script>ignore()</script>",
            )
    reader._html = AsyncMock(side_effect=pages.__getitem__)
    result = asyncio.run(reader.read())
    for source in reader.org.sources:
        items = [item for item in result.items if item.sourceUrl == source]
        assert [item.publishDate.day for item in items] == [24, 23]
        assert all(item.title == "Başlık" and item.content == "Bir\n\nİki" for item in items)
        expected_image = urljoin(source, "/foto.jpg") if slug == "aso" and source.endswith("/haberler") else None
        assert all(item.image == expected_image for item in items)
    assert reader._html.await_count == len(pages)


def test_izto_uses_public_feed_and_sorts_past_pinned_items(monkeypatch):
    reader = reader_for("izto")
    reader._html = AsyncMock()
    rows = [{"slug_tr": slug, "date_notice": f"2026-12-{day}", "publish_date": f"2026-12-{day} {hour}:00:00",
             "header_tr": slug, "content_tr": "<p>Haber</p><script>ignore()</script>", "pinned": pinned}
            for slug, day, hour, pinned in (("pinned", 23, 10, "Evet"), ("new", 24, 10, "Hayır"),
                                           ("later", 23, 16, "Hayır"), ("//other.invalid", 25, 10, "Hayır"))]
    download = AsyncMock(return_value=json.dumps({"notices": {"data": rows}}).encode())
    monkeypatch.setattr(regional, "download", download)
    result = asyncio.run(reader.read())
    for source in reader.org.sources:
        category = source.rsplit("/", 1)[1]
        download.assert_any_await(f"https://api.izto.org.tr/api/web/notice_categories/{category}?page=1",
                                  reader.settings, "application/json")
        items = [item for item in result.items if item.sourceUrl == source]
        assert [item.url for item in items] == [source + "/new", source + "/later"]
        assert all(item.content == "Haber" for item in items)
    reader._html.assert_not_awaited()


def test_konya_embedded_articles_preserve_same_day_order():
    reader = reader_for("kto")
    source = reader.org.sources[0]
    listing = '<script type="application/json" id="haber-data-x">invalid</script>'
    for index, slug in enumerate(("a", "a", "../bad", "b", "c")):
        row = {"slug": slug, "baslik": slug, "tarih": "23 Aralık 2026", "kapak": "uploads/photo.jpg",
               "ozet": "Kısa...", "icerik": "<p>Bir</p><p>İki</p>"}
        listing += f'<script id="haber-data-{index}" type="application/json">{json.dumps(row)}</script>'
    reader._html = AsyncMock(return_value=listing)
    result = asyncio.run(reader.read())
    assert [item.url for item in result.items] == [source + "?haber=a", source + "?haber=b"]
    assert all(item.content == "Bir\n\nİki" and item.image == urljoin(source, "uploads/photo.jpg")
               for item in result.items)
    reader._html.assert_awaited_once_with(source)


def test_missing_aso_date_does_not_use_dates_in_prose():
    reader = reader_for("aso")
    reader._html = AsyncMock(return_value=(
        '<section class="section-content"><div class="container text-justify"><div class="row">'
        '<div class="col-md-12"><p>Son gün 25 Aralık 2026.</p></div></div></div></section>'
    ))
    card = Card("https://www.aso.org.tr/post/example", "Başlık", None)
    result = asyncio.run(regional.article(reader, card))
    assert isinstance(result, UndatedArticle) and result.publishDate is None
