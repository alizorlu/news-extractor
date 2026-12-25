import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import urljoin

import pytest

from app.config import Settings
from app.energy import EnergyReader
from app.energy.catalog import ENERGY


class GridReader(EnergyReader):
    def __init__(self, slug, pages):
        state = SimpleNamespace(settings=Settings(), parser_limiter=None)
        super().__init__(slug, SimpleNamespace(app=SimpleNamespace(state=state)))
        self._html = AsyncMock(side_effect=pages.__getitem__)

    async def _parse(self, func, *args):
        return func(*args)

def next_page(**props):
    data = json.dumps({"props": {"pageProps": props}}).replace("<", r"\u003c")
    return f'<script type="application/json" id="__NEXT_DATA__">{data}</script>'


def record(day, slug, **meta):
    return {"publish_at": f"2026-12-{day}T12:00:00.000Z", "slug": slug, "title": f"Başlık {day}",
            "meta": {"content": "<p>Bir</p><script>no()</script><p>İki</p>", **meta}}


@pytest.mark.parametrize("slug", ["euas", "teias", "tenmak"])
def test_category_limits_and_embedded_articles(slug):
    news, notices = ENERGY[slug].sources
    pages = {}
    for url, days in [(news, (20, 24, 23)), (notices, (11, 13, 12))]:
        rows = [record(day, str(day)) for day in days]
        rows += [rows[1], record(25, "../bad"), record(26, "bad", link="//other.test/item"),
                 record(27, "bad", link="http://example.org/"), dict(record(28, "bad"), public=False)]
        pages[url] = next_page(payload={"data": rows})
    reader = GridReader(slug, pages)
    result = asyncio.run(reader.read())
    assert [item.url for item in result.items] == [news + "/24", news + "/23", notices + "/13", notices + "/12"]
    assert [item.sourceUrl for item in result.items] == [news, news, notices, notices]
    assert all(item.content == "Bir\n\nİki" for item in result.items)
    assert reader._html.await_count == 2


def test_attachment_only_announcement_never_follows_download():
    source = ENERGY["teias"].sources[1]
    row = record(16, "plan", content="")
    detail = next_page(item=row) + (
        '<main><table><tr><th scope="row">Taslak Plan</th>'
        '<td><a href="https://webim.teias.gov.tr/file/123?download">İndir</a></td></tr></table></main>'
    )
    reader = GridReader("teias", {source: next_page(payload={"data": [row]}), source + "/plan": detail})
    card, = asyncio.run(reader._list(source))
    item = asyncio.run(reader._article(card))
    assert item.content == "Taslak Plan" and item.contentSource == "listing_only"
    assert item.publishDate.isoformat() == "2026-12-16"
    assert reader._html.await_count == 2


def test_only_dated_same_origin_pdf_links():
    source = ENERGY["euas"].sources[1]
    rows = [record(10, "ok", link="/report.pdf#page=1"), record(13, "bad", link="//other.test/file.pdf"),
            dict(record(14, "bad", link="/undated.pdf"), publish_at="2026-12")]
    reader = GridReader("euas", {source: next_page(payload={"data": rows})})
    card, = asyncio.run(reader._list(source))
    assert card.url == "https://www.euas.gov.tr/report.pdf" and card.published.day == 10


@pytest.mark.parametrize(("slug", "listing", "detail"), [
    ("tedas", '<a href="{href}"><img data-src="/photo.jpg"><p class="description h-100">Başlık</p>'
     '<strong class="description">{day}.12.2026</strong></a>',
     '<div class="card-body resim-yazi"><h3 class="st-iconbox-title">Başlık</h3><img src="/file.pdf">'
     '<p>Metin</p><a href="/file.pdf"><i class="fa fa-download"></i>Dosyayı İncele</a></div>'),
    ("epias", '<div class="haber-list-item"><img src="/images/default.jpg">'
     '<p class="haber-title"><a href="{href}">Başlık</a></p><p class="haber-date">{day}.12.2026</p></div>',
     '<meta property="og:image" content="/photo.jpg"><div class="duyuru resizable"><p>Metin</p></div>'),
])
def test_html_lists_and_clean_detail(slug, listing, detail):
    pages = {}
    for i, source in enumerate(ENERGY[slug].sources):
        pages[source] = listing.format(href="//other.test/Details/x", day=25)
        for day in (20, 23, 22):
            path = f"/Details/{i}/{day}"
            pages[source] += listing.format(href=path, day=day)
            pages[urljoin(source, path)] = detail
    result = asyncio.run(GridReader(slug, pages).read())
    count = len(ENERGY[slug].sources)
    assert [item.publishDate.day for item in result.items] == [23] * count + [22] * count
    assert all(item.title == "Başlık" and item.content == "Metin" and item.image.endswith("/photo.jpg")
               for item in result.items)
