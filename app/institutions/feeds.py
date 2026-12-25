"""Bounded public feed downloads and WHO and Danıştay news parsing."""

import json
from urllib.parse import quote

import aiohttp
from lxml import html

from app.config import Settings
from app.fetcher import FetchError, PublicResolver, _issuer_tls, _istanbul_tls, _read_body, _validate_url
from .parsers import Card, body_text, clean, image_url, published


WHO_NEWS = (
    "https://www.who.int/api/hubs/newsitems?sf_site=15210d59-ad60-47ff-a542-7ed76645f0c7"
    "&sf_provider=OpenAccessDataProvider&sf_culture=en&$orderby=PublicationDateAndTime%20desc"
    "&$select=Title,ItemDefaultUrl,FormatedDate,Tag,ThumbnailUrl&$top=5"
)
DANISTAY = "https://www.danistay.gov.tr"
ARCHIVES = {"haber-arsiv": "haberler", "duyuru-arsiv": "duyurular", "guncel-karar-arsiv": "guncelKararlar"}


def feed_url(slug: str, source: str) -> str:
    if slug == "who":
        return WHO_NEWS
    category = ARCHIVES[source.rsplit("/", 1)[1]]
    return f"https://api.danistay.gov.tr/api/v1/tr/{category}/manset"


async def download(
    url: str, settings: Settings, mime: str, *, form: dict | None = None, payload: dict | None = None,
    referer: str | None = None,
) -> bytes:
    target = _validate_url(url)
    # Vakıf Katılım sometimes sends a deflate response without a zlib header.
    encoding = "identity" if target.host == "www.vakifkatilim.com.tr" else "gzip, deflate"
    resolver = PublicResolver()
    try:
        async with aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(resolver=resolver), trust_env=False, auto_decompress=False,
            timeout=aiohttp.ClientTimeout(total=settings.fetch_timeout_seconds),
            headers={"User-Agent": settings.user_agent, "Accept-Encoding": encoding, "Accept": mime},
        ) as session:
            tls = _istanbul_tls() if target.host == "www.kvkk.gov.tr" else True
            if target.host == "www.sabancivakfi.org":
                # This feed needs OpenSSL's TLS 1.2 defaults and the missing RapidSSL intermediate.
                tls = _issuer_tls("RapidSSLTLSRSACAG1.pem", openssl_defaults=True)
            if form is not None or payload is not None:
                headers = {"Referer": referer} if referer else {}
                request = session.post(target, data=form, json=payload, headers=headers, allow_redirects=False, ssl=tls)
            else:
                request = session.get(target, allow_redirects=False, ssl=tls)
            async with request as response:
                if response.status != 200:
                    raise FetchError("source_failed", "News feed unavailable.", 502, response.status)
                return await _read_body(response, settings.max_html_bytes)
    finally:
        await resolver.close()


def _who(row: dict) -> Card:
    path = row["ItemDefaultUrl"]
    if not path.startswith("/") or path.startswith("//"):
        raise ValueError("Invalid WHO item")
    url = "https://www.who.int/news/item" + path
    image = image_url(url, [row.get("ThumbnailUrl") or ""])
    return Card(url, clean(row["Title"]), published(row["FormatedDate"]), image)


def _danistay(row: dict) -> Card:
    if row.get("dokuman"):
        # The archive publishes a summary, linking directly to the court decision PDF.
        url = f"{DANISTAY}/assets/pdf/guncelKararlar/{quote(row['dokuman'], safe='')}"
        title = f"Danıştay Güncel Karar — {row['id']}"
        return Card(url, title, published(row["tarih"]), content=clean(row["ozet"]))
    kind = "haber" if "haberTarih" in row else "duyuru"
    url = f"{DANISTAY}/{kind}/{int(row['id'])}"
    image = row.get("kapakResmi")
    if image:
        image = f"{DANISTAY}/assets/images/haber/kapak/{quote(image, safe='')}"
    fragment = html.fragment_fromstring(row.get("icerik") or row.get("ozet") or "", create_parent="div")
    return Card(url, clean(row["baslik"]), published(row[kind + "Tarih"]), image, body_text(fragment))


def parse_feed(slug: str, data: bytes) -> list[Card]:
    rows = json.loads(data)
    if slug == "who":
        rows = rows["value"]
    if not isinstance(rows, list):
        raise ValueError("Invalid feed")
    cards = {}
    for row in rows:
        try:
            card = _who(row) if slug == "who" else _danistay(row)
            if card.title and card.published and (slug == "who" or card.content):
                cards.setdefault(card.url, card)
        except (ValueError, TypeError, KeyError, AttributeError, html.etree.ParserError):
            continue
    return sorted(cards.values(), key=lambda card: card.published, reverse=True)
