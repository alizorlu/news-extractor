"""Read the public KAP disclosure page independently of the list cache."""

import json
import re
from datetime import datetime
from urllib.parse import urljoin

import aiohttp
import anyio
from anyio import to_process
from fastapi import HTTPException, Path, Request
from lxml import html
from pydantic import BaseModel, Field

from .config import Settings
from .fetcher import FetchError, PublicResolver, _read_body, fetch_html
from .kap import TR, Disclosure
from .pdf import pdf_text as _pdf_text


class Attachment(BaseModel):
    name: str
    url: str


class KapDetail(Disclosure):
    success: bool = True
    content: str
    attachments: list[Attachment]
    attachment_content: str | None = Field(
        default=None, description="KAP Word çıktısı ve okunabilen PDF eklerinin dosya adlarıyla birlikte metni.",
    )


def _metadata(tree, index):
    # Decode the public Next.js data records as JSON without running page scripts.
    chunks = []
    for script in tree.iter("script"):
        raw = script.text or ""
        if not raw.startswith("self.__next_f.push("):
            continue
        try:
            record, _ = json.JSONDecoder().raw_decode(raw, len("self.__next_f.push("))
        except json.JSONDecodeError:
            continue
        if isinstance(record, list) and len(record) == 2 and record[0] == 1 and isinstance(record[1], str):
            chunks.append(record[1])
    data = "".join(chunks)
    for match in re.finditer(r'"disclosureBasic"\s*:\s*(?=\{)', data):
        item, _ = json.JSONDecoder().raw_decode(data, match.end())
        if str(item.get("disclosureIndex")) == str(index):
            return item
    raise ValueError("Missing KAP record")


def _content(area):
    for node in list(area.iterdescendants()):
        if not isinstance(node.tag, str):
            continue
        if (node.tag in {"script", "style", "button"} or "hidden" in node.attrib
                or "display:none" in "".join(node.get("style", "").lower().split())
                or {"content-en", "taxonomy-field-name-cell", "taxonomy-field-name"}.intersection(node.classes)):
            node.drop_tree()
    for node in area.iter("p", "br", "li", "tr", "td", "th", "h1", "h2", "h3"):
        separator = " | " if node.tag in ("td", "th") else "\n"
        node.tail = separator + (node.tail or "")
    lines = []
    for line in area.text_content().splitlines():
        cells = [" ".join(cell.split()) for cell in line.split("|")]
        text = " | ".join(cell for cell in cells if cell and cell != "[]")
        if text and text not in {"Türkçe", "İngilizce"}:
            lines.append(text)
    return "\n".join(lines)


def _word_text(payload: bytes) -> str:
    # KAP's Bildirimler.doc is an HTML document, not a binary Word file.
    if b"<body" not in payload.lower():
        return ""
    tree = html.fromstring(payload, parser=html.HTMLParser(encoding="utf-8", no_network=True))
    body = tree.find("body")
    if body is None:
        return ""
    return "\n".join(line for line in _content(body).splitlines() if not re.fullmatch("-{10,}", line))


async def _download_document(session: aiohttp.ClientSession, url: str, limit: int) -> bytes:
    async with session.get(url, allow_redirects=False) as response:
        if response.status != 200 or response.content_type not in {
            "application/msword", "text/html", "application/pdf", "application/octet-stream",
        }:
            return b""
        return await _read_body(response, limit)


async def _document_text(session, url: str, limit: int, limiter: anyio.CapacityLimiter, *, pdf=False) -> str:
    try:
        payload = await _download_document(session, url, limit)
        if not payload:
            return ""
        if pdf:
            async with limiter:
                return await _pdf_text(payload)
        return await to_process.run_sync(_word_text, payload, cancellable=True, limiter=limiter)
    except (aiohttp.ClientError, FetchError, OSError, ValueError, html.etree.ParserError):
        return ""


async def attachment_text(detail: KapDetail, settings: Settings, limiter: anyio.CapacityLimiter) -> str | None:
    if not detail.attachments:
        return None
    word_url = f"https://www.kap.org.tr/tr/api/notification/export/word/{detail.disclosureIndex}"
    pdfs = [file for file in detail.attachments if file.name.lower().endswith(".pdf")]
    parts = []
    limit = settings.max_html_bytes
    resolver = PublicResolver()
    try:
        # Enrichment is optional. A slow or broken file must not lose the disclosure.
        with anyio.move_on_after(settings.extraction_timeout_seconds):
            async with aiohttp.ClientSession(
                connector=aiohttp.TCPConnector(resolver=resolver),
                headers={"User-Agent": settings.user_agent, "Accept-Encoding": "gzip, deflate"},
                timeout=aiohttp.ClientTimeout(total=min(settings.fetch_timeout_seconds, 10)),
                auto_decompress=False, cookie_jar=aiohttp.DummyCookieJar(), trust_env=False,
            ) as session:
                word = await _document_text(session, word_url, limit, limiter)
                if word:
                    parts.append(word)
                for file in pdfs[:5]:
                    text = await _document_text(session, file.url, limit, limiter, pdf=True)
                    if text:
                        parts.append(f"{file.name}\n{text}")
    finally:
        await resolver.close()
    return "\n\n".join(parts) or None


def parse_detail(page: str, index: int) -> KapDetail:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    data = _metadata(tree, index)
    areas = tree.find_class("disclosureScrollableArea")
    if data.get("isBlocked") or not areas:
        raise ValueError("No published content")
    url = f"https://www.kap.org.tr/tr/Bildirim/{index}"
    files = {}
    for link in tree.xpath("//a[contains(@href, '/api/file/download/')]"):
        target = urljoin(url, link.get("href"))
        if re.fullmatch(r"https://www\.kap\.org\.tr/tr/api/file/download/[\w-]+", target):
            name = " ".join(link.text_content().split())
            if name and (target not in files or len(name) < len(files[target].name)):
                files[target] = Attachment(name=name, url=target)
    content = "\n\n".join(dict.fromkeys(_content(area) for area in areas)).strip()
    if not content:
        raise ValueError("Empty disclosure")
    summary = data.get("summary") or ""
    if not summary.strip():
        match = re.search(r"^Özet Bilgi\s*\|\s*([^\n]+)", content, re.M)
        summary = match.group(1) if match else ""
    return KapDetail(
        disclosureIndex=index, companyTitle=data["companyTitle"],
        stockCodes=[c.strip().upper() for c in (data.get("stockCode") or "").split(",") if c.strip()],
        title=data["title"], summary=summary.strip() or None, disclosureClass=data["disclosureClass"],
        publishDate=datetime.strptime(data["publishDate"], "%Y.%m.%d %H:%M:%S").replace(tzinfo=TR),
        url=url, content=content, attachments=list(files.values()),
    )


async def kap_detail(
    request: Request,
    disclosureIndex: int = Path(gt=0, le=999_999_999, description="GET /news/kap → items[].disclosureIndex"),
) -> KapDetail:
    """KAP bildiriminin Türkçe metnini, ek bağlantılarını ve okunabilen ek metnini getirir."""
    state = request.app.state
    settings = state.settings
    try:
        state.request_limiter.acquire_nowait()
    except anyio.WouldBlock as exc:
        raise HTTPException(503, detail={"code": "busy", "message": "Retry shortly."},
                            headers={"Retry-After": "2"}) from exc
    try:
        page = await fetch_html(
            f"https://www.kap.org.tr/tr/Bildirim/{disclosureIndex}",
            timeout_seconds=settings.fetch_timeout_seconds, user_agent=settings.user_agent,
            max_bytes=settings.max_html_bytes, max_redirects=0,
        )
        with anyio.fail_after(settings.extraction_timeout_seconds):
            detail = await to_process.run_sync(
                parse_detail, page.html, disclosureIndex, cancellable=True, limiter=state.parser_limiter,
            )
        detail.attachment_content = await attachment_text(detail, settings, state.parser_limiter)
        return detail
    except FetchError as exc:
        if exc.upstream_status == 404:
            raise HTTPException(404, detail={"code": "kap_not_found", "message": "Disclosure not found."}) from None
        if exc.status_code == 504:
            raise HTTPException(504, detail={"code": "kap_timeout", "message": "KAP timed out."}) from None
        raise HTTPException(exc.status_code, detail={"code": exc.code, "message": exc.message}) from None
    except TimeoutError:
        raise HTTPException(504, detail={"code": "kap_timeout", "message": "KAP timed out."}) from None
    except (ValueError, KeyError, TypeError, AttributeError, html.etree.ParserError):
        raise HTTPException(502, detail={"code": "kap_failed", "message": "Invalid KAP disclosure."}) from None
    finally:
        state.request_limiter.release()
