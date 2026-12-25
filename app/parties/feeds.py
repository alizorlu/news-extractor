"""Public JSON feeds used by the Saadet and Anahtar Parti news pages."""

import json
import re
from datetime import datetime, timedelta, timezone
from html import unescape
from urllib.parse import urlsplit

from lxml import html

from app.institutions.parsers import Card, body_text, clean, image_url, published
from app.models import InstitutionArticle


SAADET = "https://admin.saadet.org.tr/veriler/api.php?resource="
FEEDS = {
    "saadet": SAADET + "haberler&mode=page&page=1&hero_size=3&grid_size=9&lang=1&include_slug=1",
    "anahtarparti": "https://www.anahtarparti.org/wp-json/wp/v2/posts?_embed=wp:featuredmedia,wp:term&per_page=2&page=1",
}


def _body(value: str) -> str:
    return body_text(html.fragment_fromstring(value, create_parent="div"))


def parse_feed(slug: str, source: str, payload: bytes) -> list[Card]:
    data = json.loads(payload)
    rows = data["hero"] + data["veri"] if slug == "saadet" else data
    cards = {}
    for row in rows:
        try:
            if slug == "saadet":
                code = row["kod"].strip("/")
                if not re.fullmatch(r"[\w-]+", code):
                    continue
                url = f"https://www.saadet.org.tr/{code}"
                stamp = datetime.fromtimestamp(int(row["tarih"]), timezone(timedelta(hours=3))).replace(tzinfo=None)
                title = clean(unescape(row["baslik"]))
                image = image_url("https://admin.saadet.org.tr/resimler/haberler/", [row.get("resim") or ""])
                content = None
            else:
                url = row["link"]
                target = urlsplit(url)
                if target.scheme != "https" or target.netloc != urlsplit(source).netloc:
                    continue
                stamp = published(row["date"])
                title = _body(row["title"]["rendered"])
                content = _body(row["content"]["rendered"])
                media = row.get("_embedded", {}).get("wp:featuredmedia", [])
                image = image_url(url, [item.get("source_url") or "" for item in media])
                if not content:
                    continue
            if title and stamp:
                cards[url] = Card(url, title, stamp, image, content)
        except (KeyError, ValueError, TypeError, AttributeError, OverflowError, OSError, html.etree.ParserError):
            continue
    return sorted(cards.values(), key=lambda card: card.published, reverse=True)


def saadet_detail(card: Card, payload: bytes) -> InstitutionArticle:
    value = json.loads(payload)["veri"]["haber"]["detay"]
    content = _body(unescape(value))
    if not content or not card.published:
        raise ValueError("Incomplete Saadet news")
    return InstitutionArticle(title=card.title, url=card.url, publishDate=card.published.date(),
                              content=content, image=card.image)
