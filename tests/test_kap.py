import json
from datetime import date
from shutil import which
from unittest.mock import AsyncMock

import anyio
import pytest
from fastapi.testclient import TestClient

from app import kap, kap_detail, main
from app.config import Settings
from app.fetcher import FetchError, FetchResult


def row(index, code="ABC, XYZ", kind="ODA"):
    return {"disclosureBasic": dict(disclosureIndex=index, companyTitle="Örnek", stockCode=code,
            title="Bildirim", publishDate="01.01.2025 12:00:00", disclosureClass=kind)}


def test_kap_feed(monkeypatch):
    day = date(2025, 1, 1)
    data = [row(3), row(1), row(3), row(2), row(4, None), row(5, "ABC", "DUY")]
    items = kap.parse_feed(json.dumps(data).encode(), day, day)
    fetch = AsyncMock(return_value=items)
    monkeypatch.setattr(kap, "download", fetch)
    with TestClient(main.create_app(Settings())) as client:
        url = "/news/kap?fromDate=2025-01-01&toDate=2025-01-01"
        result = client.get(url + "&symbol=xyz&limit=1").json()
        assert result["total"] == 3 and result["hasMore"] and result["count"] == 1
        assert result["items"][0]["url"].endswith("/Bildirim/3")
        assert result["items"][0]["publishDate"] == "2025-01-01T12:00:00+03:00"
        assert client.get(url + "&symbol=AB").json()["items"] == []
        assert [x["disclosureIndex"] for x in client.get(url + "&afterId=1").json()["items"]] == [2, 3]
        fetch.assert_awaited_once()


@pytest.mark.parametrize("query", ["limit=0", "symbol=*", "fromDate=2024-01-01&toDate=2024-01-08", "afterId=-1"])
def test_kap_validation(query):
    with TestClient(main.create_app(Settings())) as client:
        assert client.get("/news/kap?" + query).status_code == 422


def test_kap_auth_and_error(monkeypatch):
    monkeypatch.setattr(kap, "download", AsyncMock(side_effect=ValueError("private")))
    with TestClient(main.create_app(Settings(api_key="key"))) as client:
        assert client.get("/news/kap").status_code == 401
        response = client.get("/news/kap", headers={"X-API-Key": "key"})
        assert response.status_code == 502 and "private" not in response.text


def detail_page(index=42, blocked=False):
    record = row(index, "abc, XYZ")
    record["disclosureBasic"].update(publishDate="2025.01.01 12:00:00", isBlocked=blocked)
    data = json.dumps(record, ensure_ascii=False)
    scripts = "".join(
        f"<script>self.__next_f.push({json.dumps([1, chunk])})</script>"
        for chunk in (data[:10], data[10:])
    )
    return f"""<html><body>
        <div class="disclosureScrollableArea">
            <table><tr><td>Özet Bilgi</td><td>Yeni sözleşme</td></tr></table>
            <p>Şirketimiz sözleşmeyi imzaladı.</p>
            <div class="content-en">English copy</div><span hidden>Gizli</span>
        </div>
        <a href="/tr/api/file/download/abc123">Rapor.pdf</a>
        <a href="https://www.kap.org.tr/tr/api/file/download/abc123">Rapor.pdf</a>
        <a href="https://example.org/tr/api/file/download/other">Diğer.pdf</a>
        {scripts}</body></html>"""


def test_kap_detail(monkeypatch):
    url = "https://www.kap.org.tr/tr/Bildirim/42"
    fetch = AsyncMock(return_value=FetchResult(detail_page(), url, 200))
    monkeypatch.setattr(kap_detail, "fetch_html", fetch)
    word = """<html><head><title>Document and Custom Property</title></head>
        <body><h1>Örnek Şirket</h1><p>İşlem özeti</p><div>-------------------</div></body></html>"""
    download = AsyncMock(side_effect=[word.encode(), b"pdf"])
    monkeypatch.setattr(kap_detail, "_download_document", download)
    monkeypatch.setattr(kap_detail, "_pdf_text", AsyncMock(return_value="Alış Adedi: 961"))
    with TestClient(main.create_app(Settings(api_key="key"))) as client:
        assert client.get("/news/kap/42").status_code == 401
        response = client.get("/news/kap/42", headers={"X-API-Key": "key"})
    fetch.assert_awaited_once()
    assert fetch.await_args.args == (url,)
    assert [call.args[1] for call in download.await_args_list] == [
        "https://www.kap.org.tr/tr/api/notification/export/word/42",
        "https://www.kap.org.tr/tr/api/file/download/abc123",
    ]
    assert response.status_code == 200
    assert response.json() == {
        "success": True, "disclosureIndex": 42, "companyTitle": "Örnek", "stockCodes": ["ABC", "XYZ"],
        "title": "Bildirim", "summary": "Yeni sözleşme", "disclosureClass": "ODA",
        "publishDate": "2025-01-01T12:00:00+03:00", "url": url,
        "content": "Özet Bilgi | Yeni sözleşme\nŞirketimiz sözleşmeyi imzaladı.",
        "attachments": [{"name": "Rapor.pdf", "url": "https://www.kap.org.tr/tr/api/file/download/abc123"}],
        "attachment_content": "Örnek Şirket\nİşlem özeti\n\nRapor.pdf\nAlış Adedi: 961",
    }


async def test_attachment_fallbacks(monkeypatch):
    detail = kap_detail.parse_detail(detail_page(), 42)
    limiter = anyio.CapacityLimiter(1)
    download = AsyncMock(side_effect=[
        b"<html><body>Word metni</body></html>", b"invalid PDF",
        TimeoutError(), FetchError("page_too_large", "private", 413),
    ])
    monkeypatch.setattr(kap_detail, "_download_document", download)
    assert await kap_detail.attachment_text(detail, Settings(), limiter) == "Word metni"
    assert await kap_detail.attachment_text(detail, Settings(), limiter) is None
    detail.attachments.clear()
    assert await kap_detail.attachment_text(detail, Settings(), limiter) is None
    assert download.await_count == 4


@pytest.mark.skipif(not which("pdftotext"), reason="Poppler is installed in the Docker image")
async def test_pdf_with_kap_prefix():
    pdf = b"""%PDF-1.4
1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj
2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj
3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Contents 4 0 R
/Resources << /Font << /F1 5 0 R >> >> >> endobj
4 0 obj << /Length 42 >> stream
BT /F1 12 Tf 10 100 Td (ISMDL 961) Tj ET
endstream
endobj
5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj
trailer << /Root 1 0 R /Size 6 >>
%%EOF"""
    assert await kap_detail._pdf_text(b"\xac\xed\x00\x05" + pdf) == "ISMDL 961"


@pytest.mark.parametrize("index", ["abc", "0", "-1", "1000000000"])
def test_kap_detail_validation(monkeypatch, index):
    fetch = AsyncMock()
    monkeypatch.setattr(kap_detail, "fetch_html", fetch)
    with TestClient(main.create_app(Settings())) as client:
        assert client.get(f"/news/kap/{index}").status_code == 422
    fetch.assert_not_awaited()


def test_kap_detail_errors(monkeypatch):
    fetch = AsyncMock(side_effect=[
        FetchError("upstream_http_error", "private", 502, upstream_status=404),
        FetchError("fetch_timeout", "private", 504),
        FetchResult(detail_page(43), "https://www.kap.org.tr/tr/Bildirim/42", 200),
    ])
    monkeypatch.setattr(kap_detail, "fetch_html", fetch)
    with TestClient(main.create_app(Settings(max_concurrent_requests=1))) as client:
        for status, code in [(404, "kap_not_found"), (504, "kap_timeout"), (502, "kap_failed")]:
            response = client.get("/news/kap/42")
            assert response.status_code == status
            assert response.json()["detail"]["code"] == code
            assert "private" not in response.text


def test_blocked_disclosure_is_not_returned():
    with pytest.raises(ValueError):
        kap_detail.parse_detail(detail_page(blocked=True), 42)
