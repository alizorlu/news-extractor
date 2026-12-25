import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import urljoin

import pytest

from app.config import Settings
from app.foundations import FoundationReader, education
from app.models import UndatedArticle


class EducationReader(FoundationReader):
    async def _parse(self, func, *args):
        return func(*args)


def reader_for(slug):
    state = SimpleNamespace(settings=Settings(), parser_limiter=None)
    return EducationReader(slug, SimpleNamespace(app=SimpleNamespace(state=state)))


@pytest.mark.parametrize(("slug", "row", "body"), [
    ("tev", '<div class="row news-card"><div><h5>Başlık</h5><p class="time">'
     '<img src="/icon-time.png">{day}.12.2026</p></div><a class="col-sm-auto more-button" '
     'href="{url}">Devamını Oku</a></div>',
     '<div class="col-md pt-5 pt-md-0"><div class="row"><div class="col-md-12">'
     '<img src="data:image/png;base64,abc">{text}</div></div></div>'
     '<footer><div class="col-md-12">Alt bilgi</div></footer>'),
    ("tegv", '<div><a href="/photo"><img src="/thumb.png"></a><div class="description">'
     '<span class="date">{day}.12.2026</span><h4><a href="{url}">Başlık</a></h4></div></div>',
     '<meta property="og:image" content="/photo.png"><div class="container type-content mt-0">'
     '<div class="content"><div class="bg-white p-3">{text}</div></div></div>'
     '<div class="modal-body">Diğer</div>'),
])
def test_latest_two_per_archive(slug, row, body):
    reader = reader_for(slug)
    pages = {}
    for index, source in enumerate(reader.org.sources):
        pages[source] = row.format(day=26, url="//other.invalid/story")
        for day in (20, 25, 25, 24):
            url = f"../../../../post/{index}/{day}"
            pages[source] += row.format(url=url, day=day)
            if day != 20:
                pages[urljoin(source, url)] = body.format(text="<p>Bir</p><p>İki</p><script>ignore()</script>")
    reader._html = AsyncMock(side_effect=pages.__getitem__)
    result = asyncio.run(reader.read())
    assert result.count == (4 if slug == "tev" else 2)
    for source in reader.org.sources:
        items = [item for item in result.items if (item.sourceUrl or source) == source]
        assert [item.publishDate.day for item in items] == [25, 24]
        assert all(item.title == "Başlık" and item.content == "Bir\n\nİki" for item in items)
        expected = urljoin(source, "/photo.png") if slug == "tegv" else None
        assert all(item.image == expected for item in items)
    assert reader._html.await_count == len(pages)


def test_koc_preserves_archive_order_without_inferring_event_dates():
    reader = reader_for("koc")
    source = reader.org.sources[0]
    pages = {source: ""}
    for number in (5, 2, 3):
        path = f"/haber_detay.aspx?hl=tr&id={number}"
        pages[source] += (f'<div class="mainhaber"><a href="{path}"><img src="/thumb.jpg">'
                          f'<p class="haberbaslikalt">Haber {number}</p><p>Özet</p></a></div>')
        pages[urljoin(source, path)] = (
            '<div class="yazialtsag">15 Mayıs 2027</div><div class="maincizgi2ic">'
            f'<p class="icbaslik">Haber {number}</p><img src="/foto.jpg">'
            '<p>1 Mart 2026 tarihinde buluştuk.</p></div>'
        )
    reader._html = AsyncMock(side_effect=pages.__getitem__)
    result = asyncio.run(reader.read())
    assert [item.title for item in result.items] == ["Haber 5", "Haber 2"]
    assert all(isinstance(item, UndatedArticle) and item.publishDate is None for item in result.items)
    assert all(item.content == "1 Mart 2026 tarihinde buluştuk." and item.image == urljoin(source, "/foto.jpg")
               for item in result.items)


def test_sabanci_reads_embedded_press_releases(monkeypatch):
    reader = reader_for("sabancivakfi")
    source = reader.org.sources[0]
    reader._html = AsyncMock()
    rows = [None, {"url": "/broken"}]
    for path, date in (("//other.invalid/basin", "26 Aralık 2026"), ("/old", "20.12.2026"),
                       ("/first", "25 Aralık 2026"), ("/first#photo", "25 Aralık 2026"),
                       ("/second", "24.12.2026")):
        rows.append({"url": path, "fields": {"baslik": " Başlık ", "tarih": date, "resim": "/foto.jpg",
                                             "icerik": "<p>Bir</p><p>&İki</p><script>ignore()</script>"}})
    download = AsyncMock(return_value=json.dumps({"contents": rows}).encode())
    monkeypatch.setattr(education, "download", download)
    result = asyncio.run(reader.read())
    download.assert_awaited_once_with(urljoin(source, "/api/content/CategoryItems"), reader.settings,
                                      "application/json", payload={"systemName": "basinbultenleri",
                                      "tenantId": 56, "languageId": 1, "pageSize": 12})
    reader._html.assert_not_awaited()
    assert [item.url for item in result.items] == [urljoin(source, path) for path in ("/first", "/second")]
    assert [item.publishDate.day for item in result.items] == [25, 24]
    assert all(item.content == "Bir\n\n&İki" and item.image == urljoin(source, "/foto.jpg") for item in result.items)
