import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import urljoin

import pytest

from app.config import Settings
from app.energy import EnergyReader, fuels


class FuelReader(EnergyReader):
    async def _parse(self, func, *args):
        return func(*args)


def reader_for(slug, listing, detail):
    state = SimpleNamespace(settings=Settings(), parser_limiter=None)
    reader = FuelReader(slug, SimpleNamespace(app=SimpleNamespace(state=state)))
    reader._html = AsyncMock(side_effect=lambda url: listing if url == reader.org.sources[0] else detail)
    return reader


@pytest.mark.parametrize(("slug", "row", "detail"), [
    ("botas", '<div class="haberler"><a href="{url}" title="Başlık"><h4>Baş...</h4>'
     '<p><span>{day} Aralık 2026</span></p></a></div>',
     '<div class="col right_aln"><h1>Başlık</h1>{body}<p class="small">Tarih</p></div>'),
    ("tpao", '<div class="home__news--box"><a href="{url}"></a>'
     '<div class="box__container--date"><p>{day}</p><p>Aralık</p><p>2026</p></div>'
     '<h5><a href="http://www.tpao.gov.tr/haberler/old">Başlık</a></h5></div>',
     '<div class="news__details--content"><h3 class="news__details--title">Başlık</h3>{body}'
     '<div class="global__page--gallery row"><figcaption>1</figcaption></div></div>'),
    ("tupras", '<div class="c-news__item filter-item"><a href="{url}"></a>'
     '<h4 class="c-news__date">{day} Aralık 2026</h4><h4 class="c-news__title">Başlık</h4></div>',
     '<article class="press-bulletin"><div><div class="u-flex--social">Paylaş</div><h1>Başlık</h1>'
     '{body}<div class="u-buttons">Geri</div></div></article>'),
    ("petrolofisi", '<section class="article-module"><div class="box position-relative"><h3>Başlık</h3>'
     '<div class="text-muted">{day}.12.2026</div><a href="{url}">Detaylı Bilgi</a></div></section>',
     '<div class="content-parts row"><div>{body}</div></div>'),
])
def test_latest_two_articles(slug, row, detail):
    listing = "".join(row.format(url=f"/haberler-ve-duyurular/{day}", day=day) for day in (20, 23, 22, 23))
    listing += row.format(url="//other.invalid/story", day=24)
    reader = reader_for(slug, listing, detail.format(body="<p>Bir</p><p>İki</p><script>ignore()</script>"))
    result = asyncio.run(reader.read())
    assert [item.publishDate.day for item in result.items] == [23, 22]
    assert all(item.title == "Başlık" and item.content == "Bir\n\nİki" for item in result.items)
    assert reader._html.await_count == 3


def test_socar_relisted_article_uses_detail_date():
    listing = '<div id="pressNews">' + "".join(
        f'<div class="card"><h6><a href="/basin-bultenleri/{n}">Kısa...</a></h6>'
        '<div id="blogDate">22.12.2026</div></div>' for n in range(3)
    ) + '</div>'
    reader = reader_for("socar", listing, "")

    def fetch(url):
        if url == reader.org.sources[0]:
            return listing
        date = "14.10.2025" if url.endswith("/1") else "22.12.2026"
        return (f'<section id="news"><div class="sub-container"><h2>Başlık {url[-1]}</h2>'
                f'<div id="blogDate">{date}</div><div><p>Metin</p></div><div>Geri Dön</div></div></section>')

    reader._html.side_effect = fetch
    result = asyncio.run(reader.read())
    assert [item.title for item in result.items] == ["Başlık 0", "Başlık 2"]
    assert all(item.content == "Metin" for item in result.items)
    assert reader._html.await_count == 4


def test_opet_preserves_feed_order_without_inventing_publication_dates(monkeypatch):
    paths = ["//other.invalid/story", "/basin-bultenleri/b", "/basin-bultenleri/b", "/basin-bultenleri/a"]
    data = {"Items": [{"DetailUrl": path, "Title": path[-1], "ImageUrl": "/photo.jpg"} for path in paths]}
    download = AsyncMock(return_value=json.dumps(data).encode())
    monkeypatch.setattr(fuels, "download", download)
    reader = reader_for("opet", "", '<article class="page-body"><p>1 Ağustos 2026 tarihinde...</p></article>')
    result = asyncio.run(reader.read())
    source = reader.org.sources[0]
    download.assert_awaited_once_with(urljoin(source, "/api/newsbulletin"), reader.settings, "application/json")
    assert [item.title for item in result.items] == ["b", "a"]
    assert all(item.publishDate is None and item.image == urljoin(source, "/photo.jpg") for item in result.items)
