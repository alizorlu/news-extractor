import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import urljoin

import pytest
from fastapi import HTTPException

from app.chambers import associations
from app.chambers.catalog import CHAMBERS
from app.config import Settings
from app.fetcher import FetchError
from app.institutions import Reader


class AssociationReader(Reader):
    catalog = CHAMBERS
    _list = associations.list_cards
    _article = associations.article

    async def _parse(self, func, *args):
        return func(*args)


def reader_for(slug):
    state = SimpleNamespace(settings=Settings(), parser_limiter=None)
    return AssociationReader(slug, SimpleNamespace(app=SimpleNamespace(state=state)))


@pytest.mark.parametrize(("slug", "row", "detail"), [
    ("tobb", '<table class="archive-table"><tr><td><a href="{url}"><img src="/small.jpg"></a></td>'
     '<td><em>{day}.12.2026</em><em></em><a href="{url}">Başlık</a></td></tr></table>',
     '<div id="subpage-content"><h3>Başlık</h3><div><img src="/photo.jpg"><p><b>Tarih / Ankara</b></p>'
     '<br>Bir</div><div><p>İki</p></div></div>'),
    ("deik", '<div class="entry-c"><div class="entry-title"><a href="{url}">Başlık</a></div>'
     '<ul class="entry-meta"><li>{day} Aralık 2026 Salı</li><li>Konsey</li></ul></div>',
     '<section id="content"><div><p>Bir</p><p>İki<img src="/photo.jpg"></p>'
     '<div class="widget other-list"><p>Diğer</p></div></div></section>'),
    ("tim", '<div class="list-news"><a href="{url}"><img src="/Ticaret Heyetleri/photo.jpg"><div class="card-body">'
     '<div class="card-title">Başlık</div><div class="date">{day} Aralık 2026</div></div></a></div>',
     '<meta property="og:image" content="/default-tr.png"><article><div class="page-text">'
     '<div><p>Bir</p></div><p>İki</p><script>ignore()</script></div></article>'),
    ("tusiad", '<div class="catItemView"><h3 class="catItemTitle"><a href="{url}">Başlık</a></h3>'
     '<span class="catItemDateCreated">{day} Aralık 2026</span></div>',
     '<div class="itemIntroText">Bir</div><div class="itemFullText"><img src="/photo.jpg">İki</div>'),
    ("musiad", '<section aria-label="Duyurular"><ul><li><a href="{url}"><img src="/megaphone.svg">'
     '<div><p>Başlık</p><span><span>{day}.12.2026</span></span></div></a></li></ul></section>',
     '<meta property="og:image" content="/photo.jpg"><article><div class="text-justify article-body">'
     '<p>Bir</p><p>İki</p></div></article>'),
    ("ito", '<a class="{box}" href="{url}"><article><time>{day} Aralık 2026</time>'
     '<h4>Başlık</h4><p>Özet</p></article></a>',
     '<meta property="og:image" content="/photo.jpg"><article><div class="searchContent custom-content">Bir</div>'
     '<div class="gray searchContent custom-content">İki</div></article><section>Diğer</section>'),
    ("iso", '<ul class="content-list"><li><div class="list-content"><h2>Başlık</h2>'
     '<ul><li class="list-item-date">{day}.12.2026</li></ul><a href="{url}">Detay</a></div></li></ul>',
     '<div id="article-text"><h2>Başlık</h2><ul id="article-info"><li>Tarih</li></ul>'
     '<figure><img src="/photo.jpg"></figure><p>Bir</p><p>İki</p></div>'),
])
def test_newest_two_per_official_listing(slug, row, detail):
    reader = reader_for(slug)
    pages = {}
    for i, source in enumerate(reader.org.sources):
        # İTO pins older announcements before the most recent ones.
        path = "/Sayfalar/Detay.php?rid={}&amp;lst=Haberler" if slug == "tobb" else f"/tr/haberler/{i}-{{}}"
        paths = [(day, path.format(day)) for day in (12, 23, 23, 22)]
        paths.append((24, "//other.invalid" + path.format(24)))
        box = "announcements-box" if i else "list-box"
        pages[source] = "".join(row.format(day=day, url=url, box=box) for day, url in paths)
    reader._html = AsyncMock(side_effect=lambda url: pages.get(url, detail))
    result = asyncio.run(reader.read())
    assert result.count == 2 * len(pages)
    for source in pages:
        items = [item for item in result.items if item.sourceUrl == (source if len(pages) > 1 else None)]
        assert [item.publishDate.day for item in items] == [23, 22]
        assert all(item.title == "Başlık" and item.content == "Bir\n\nİki" for item in items)
        photo = "/Ticaret%20Heyetleri/photo.jpg" if slug == "tim" else "/photo.jpg"
        assert all(item.image == urljoin(source, photo) for item in items)
    assert reader._html.await_count == 3 * len(pages)


def test_tusiad_refusal_is_reported_without_retry_or_alternate_host():
    reader = reader_for("tusiad")
    reader._html = AsyncMock(side_effect=FetchError("upstream_http_error", "Forbidden", 502, 403))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(reader.read())
    assert exc.value.detail["code"] == "source_blocked"
    reader._html.assert_awaited_once_with(reader.org.sources[0])
