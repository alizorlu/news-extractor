from unittest.mock import AsyncMock
from urllib.parse import urljoin

from fastapi.testclient import TestClient

from app.config import Settings
from app.foundations import FoundationReader
from app.foundations.catalog import FOUNDATIONS
from app.main import create_app


def test_tema_keeps_two_per_source_and_full_titles(monkeypatch):
    pages = {}
    for index, url in enumerate(FOUNDATIONS["tema"].sources):
        pages[url] = '<div class="news">'
        for day in (1, 3, 2):
            detail = f"{url}/{day}"
            pages[url] += (
                f'<a class="box" href="{detail}"><img src="/kapak.jpg"><div class="text font">Kısa...</div>'
                f'<div class="date">{day}.0{index + 1}.2026<span>Pazartesi</span></div></a>'
            )
            pages[detail] = ('<h1 class="title font">Tam başlık</h1><div class="content-item">'
                             '<div class="font"><p>Haber metni</p></div></div><footer>İletişim</footer>')
        pages[url] += "</div>"

    fetch = AsyncMock(side_effect=pages.__getitem__)
    monkeypatch.setattr(FoundationReader, "_html", fetch)
    with TestClient(create_app(Settings())) as client:
        data = client.get("/vakiflar/tema").json()
    assert data["count"] == 4 and fetch.await_count == 6
    assert [row["publishDate"] for row in data["items"]] == [
        "2026-02-03", "2026-02-02", "2026-01-03", "2026-01-02",
    ]
    for row in data["items"]:
        assert row["url"].startswith(row["sourceUrl"] + "/")
        assert row["title"] == "Tam başlık" and row["content"] == "Haber metni"
        assert row["image"] == "https://www.tema.org.tr/kapak.jpg"


def test_iksv_archive_filters_urls_and_sorts_embedded_records(monkeypatch):
    source, = FOUNDATIONS["iksv"].sources
    pages = {source: """<script>var portletData = [
        {"headline":"Eski","date1":"01.01.2026 00:00:00","url":"/tr/haberler/eski",},
        {"headline":"Dış","date1":"07.01.2026 00:00:00","url":"//other.invalid/story",},
        {"headline":"Ödüller","date1":"04.01.2026 11:00:00","url":"/tr/haberler/odul",},
        {"headline":"Bozuk",},
        {"headline":"Film","date1":"04.01.2026 16:00:00","url":"/tr/haberler/film",},
    ]</script>"""}
    for path in ("odul", "film"):
        pages[urljoin(source, "/tr/haberler/" + path)] = (
            f'<h1></h1><h1>{path} haberi</h1><div class="row dfc"><div class="col-md-12 text">'
            '<div><img src="/afis.jpg"><p>Festival</p></div></div></div>'
        )
    fetch = AsyncMock(side_effect=pages.__getitem__)
    monkeypatch.setattr(FoundationReader, "_html", fetch)
    with TestClient(create_app(Settings())) as client:
        data = client.get("/vakiflar/iksv").json()
    assert [row["title"] for row in data["items"]] == ["film haberi", "odul haberi"]
    assert data["items"][0]["image"] == "https://film.iksv.org/afis.jpg"
    assert fetch.await_count == 3
