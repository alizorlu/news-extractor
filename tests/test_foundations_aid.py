import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import urljoin

import pytest

from app.config import Settings
from app.foundations import FoundationReader, aid
from app.models import UndatedArticle


class AidReader(FoundationReader):
    async def _parse(self, func, *args):
        return func(*args)


def reader_for(slug):
    state = SimpleNamespace(settings=Settings(), parser_limiter=None)
    return AidReader(slug, SimpleNamespace(app=SimpleNamespace(state=state)))


LOSEV = ('<div><a href="{url}"><img src="/cover.jpg"></a><div><a href="{url}"><h2>Başlık</h2></a>'
         '<a href="{url}"><div><img alt="calendar"><span>{day}.12.2026 {hour}:10</span></div></a></div></div>')
MEHMETCIK = ('<a class="item" href="{url}"><img src="/cover.jpg"><div class="text">'
             '<div class="date">{day}.12.2026</div><h3>Başlık</h3></div></a>')
TDV = ('<article><div class="post-header"><h3><a href="{url}">Başlık</a></h3></div>'
       '<div class="excerpt">Kısa…</div><div class="grav-wrap"><img data-src="/avatar.jpg">'
       '<div class="text"><span>{day} Aralık 2026</span></div></div></article>')
IHH = ('<div><a href="{url}"><img src="/thumb.jpg"></a><div><a href="{url}"><div>Başlık</div></a>'
       '<div>Özet</div></div><div><div>İstanbul</div><div>{day}.12.2026</div></div></div>')


@pytest.mark.parametrize(("slug", "row", "detail"), [
    ("losev", LOSEV, '<div class="ck-content cms-text">{body}<div class="footer-cta-grid">Bağış</div></div>'),
    ("mehmetcik", MEHMETCIK, '<div class="content"><div class="site-desc">{body}</div>Paylaş</div>'
                            '<div class="sidebar">Diğer Haberler</div>'),
    ("tdv", TDV, '<meta property="og:image" content="/cover.jpg"><article><div class="content-inner">'
                 '<div class="tdv-wpcode-bar">Ekle</div>{body}<div class="gallery galleryid-10">Fotoğraf</div>'
                 '<div class="relpost-thumb-wrapper">İlgili Haberler</div></div></article>'),
    ("ihh", IHH, '<meta property="og:image" content="/cover.jpg"><main><div class="sc-random HtmlView">'
                 '{body}</div>İlgili</main>'),
])
def test_two_newest_unique_stories_with_clean_bodies(slug, row, detail):
    reader = reader_for(slug)
    source, = reader.org.sources
    prefix = "/duyurular/" if slug == "losev" else "/haber/"
    listing = row.format(url="//other.invalid/post", day=25, hour=10)
    listing += "".join(row.format(url=prefix + str(day), day=day, hour=10) for day in (20, 24, 24, 23))
    pages = {source: listing}
    for day in (24, 23):
        pages[urljoin(source, prefix + str(day))] = detail.format(body="<p>Bir</p><script>ignore()</script><p>İki</p>")
    reader._html = AsyncMock(side_effect=pages.__getitem__)
    result = asyncio.run(reader.read())
    assert [item.publishDate.day for item in result.items] == [24, 23]
    assert all(item.title == "Başlık" and item.image == urljoin(source, "/cover.jpg") for item in result.items)
    expected = "Özet\n\nBir\n\nİki" if slug == "ihh" else "Bir\n\nİki"
    assert all(item.content == expected for item in result.items)
    assert reader._html.await_count == 3


def test_losev_orders_same_day_announcements_by_time():
    reader = reader_for("losev")
    source, = reader.org.sources
    reader._html = AsyncMock(return_value="".join(
        LOSEV.format(url=f"/duyurular/{hour}", day=16, hour=hour) for hour in (10, 16, 13)
    ))
    cards = asyncio.run(aid.list_cards(reader, source))
    assert [card.url for card in cards[:2]] == [source + "/16", source + "/13"]


def test_missing_dates_do_not_come_from_prose_or_modification_time():
    reader = reader_for("mehmetcik")
    source, = reader.org.sources
    pages = {source: MEHMETCIK.format(url="/haber/one", day=24).replace("24.12.2026", ""),
             urljoin(source, "/haber/one"): '<meta property="article:modified_time" content="2026-12-25">'
             '<div class="content"><div class="site-desc"><p>13 Ekim 2009 tarihinde</p></div></div>'}
    reader._html = AsyncMock(side_effect=pages.__getitem__)
    result = asyncio.run(reader.read())
    item, = result.items
    assert isinstance(item, UndatedArticle) and item.publishDate is None
