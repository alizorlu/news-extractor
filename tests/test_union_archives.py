import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import urljoin

import pytest
from fastapi import HTTPException

from app.config import Settings
from app.fetcher import FetchError
from app.institutions import Reader
from app.unions import archives
from app.unions.catalog import UNIONS


class ArchiveReader(Reader):
    catalog = UNIONS
    _list = archives.list_cards
    _article = archives.article

    async def _parse(self, func, *args):
        return func(*args)


def reader_for(slug, fetch):
    state = SimpleNamespace(settings=Settings(), parser_limiter=None)
    reader = ArchiveReader(slug, SimpleNamespace(app=SimpleNamespace(state=state)))
    reader._html = AsyncMock(side_effect=fetch)
    return reader


@pytest.mark.parametrize(("slug", "row", "detail"), [
    ("turkis", '<article><h2 class="entry-title"><a href="{url}">Başlık</a></h2>'
     '<time class="updated" datetime="2026-12-26"></time>'
     '<time class="entry-date published updated" datetime="2026-12-{day}"></time></article>',
     '<article><div class="entry-content"><p>Bir</p><p>İki</p></div></article>'),
    ("disk", '<div class="homepost"><div class="rightcontp"><h2><a href="{url}">Başlık</a></h2>'
     '<div class="post-meta">on {day} Aralık 2026 15:19 /</div></div></div>',
     '<div id="middle"><div id="post-1"><h1>Başlık</h1><div class="post-meta">Tarih</div>'
     '<p>Bir</p><blockquote class="twitter-video"><p>Tweet</p></blockquote><p>İki</p>'
     '<div class="ssba">Paylaş</div></div></div>'),
    ("kesk", '<main><article><div><p>{day} Aralık 2026</p><h2><a href="{url}">Başlık</a></h2>'
     '<p>Özet</p></div></article></main>',
     '<article><header>Başlık</header><div class="content-body"><p>Bir</p><p>İki</p></div></article>'),
    ("turkegitimsen", '<a class="card card-interactive group" href="{url}"><h3>Başlık</h3>'
     '<p>1 Ocak 2027</p><div class="mt-auto flex"><span>{day} Aralık 2026</span></div></a>',
     '<meta property="og:image" content="/images/tes-logo.png"><article><p>Bir</p>'
     '<div class="prose-content mt-7"><p>İki</p></div><section>Ekler</section></article>'),
    ("egitimsen", '<article class="es-kart"><h3><a href="{url}">Başlık</a></h3>'
     '<time datetime="2026-12-{day}T12:40:00+03:00"></time></article>',
     '<div class="es-metin"><p>Bir</p><p>İki</p></div><div class="es-paylas">Paylaş</div>'),
    ("egitimis", '<a href="{url}"><div class="haber-card"><h4 class="haber-title">Başlık</h4>'
     '<p class="haber-date">{day} Aralık 2026</p></div></a>',
     '<div class="col-md-12 haber-metin"><p>Bir</p><p>İki</p></div>'),
    ("birlesikkamuis", '<a class="card" href="{url}"><span class="card-date">{day}.12.2026</span>'
     '<h3 class="card-title">Başlık</h3></a>',
     '<div class="news-article-body"><div class="article-meta">Tarih</div><button>Dinle</button>'
     '<div id="articleText"><div>Bir</div><div>İki</div></div></div>'),
])
def test_two_newest_per_archive(slug, row, detail):
    sources = UNIONS[slug].sources
    pages = {}
    for index, source in enumerate(sources):
        pages[source] = row.format(url="//other.invalid/post", day=26)
        for day in (20, 25, 25, 23):
            path = f"/duyuru?slug={index}-{day}"
            pages[source] += row.format(url=path + "#title", day=day)
            pages[urljoin(source, path)] = detail
    reader = reader_for(slug, pages.__getitem__)
    result = asyncio.run(reader.read())
    assert [item.publishDate.day for item in result.items] == sorted([25, 23] * len(sources), reverse=True)
    assert all(item.title == "Başlık" and item.content == "Bir\n\nİki" and not item.image for item in result.items)
    if len(sources) > 1:
        assert [item.sourceUrl for item in result.items] == list(sources) * 2
    assert reader._html.await_count == 3 * len(sources)


def test_egitimsen_pinned_release_does_not_displace_newer_stories():
    source = UNIONS["egitimsen"].sources[0]
    page = ('<article class="es-one-cikan"><h2><a href="/featured">Öne çıkan</a></h2>'
            '<time datetime="2026-06-15"></time></article>')
    for hour in (10, 12, 11):
        page += (f'<article class="es-kart"><h3><a href="/{hour}">Haber</a></h3>'
                 f'<time datetime="2026-12-23T{hour}:00:00+03:00"></time></article>')
    reader = reader_for("egitimsen", lambda url: page)
    cards = asyncio.run(reader._list(source))
    assert [card.url for card in cards[:2]] == [urljoin(source, "/12"), urljoin(source, "/11")]


def test_turkis_refusal_is_not_retried():
    reader = reader_for("turkis", FetchError("upstream_http_error", "Denied", 502, 403))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(reader.read())
    assert exc.value.detail["code"] == "source_blocked"
    reader._html.assert_awaited_once_with(reader.org.sources[0])
