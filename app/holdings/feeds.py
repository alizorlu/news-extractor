"""Public JSON feeds used by the holding companies' news pages."""

import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit

from lxml import html

from app.institutions.parsers import Card, body_text, clean, image_url, published


ALARKO = "https://www.alarko.com.tr/umbraco/api/news/filterall?newsYear=0&id=1275&currentPage=1&culture=tr"
DOGAN = "https://www.doganholding.com.tr/umbraco/surface/service/GetNews"
CALIK = "https://calik.com/api/Content/CategoryItems"
CALIK_QUERY = {
    "systemName": "News", "tenantId": 64, "languageId": 1, "pageSize": 50,
    "sort": [{"field": "attribute:newsyear", "direction": "desc"}, {"field": "DisplayOrder", "direction": "desc"}],
}


def _fragment(value: str) -> str:
    return body_text(html.fragment_fromstring(value, create_parent="div"))


def _block_text(block: dict) -> str:
    if "text" in block:
        return block["text"]
    separator = "\n" if block.get("type") == "list" else ""
    return separator.join(_block_text(child) for child in block.get("children", []))


def _oyak(row: dict) -> Card:
    slug = row["slug"]
    if not re.fullmatch(r"[\w-]+", slug):
        raise ValueError("Invalid news slug")
    stamp = datetime.fromisoformat(row["yayinTarihi"])
    if stamp.tzinfo:
        stamp = stamp.astimezone(timezone(timedelta(hours=3))).replace(tzinfo=None)
    paragraphs = [
        _block_text(block).strip()
        for section in row["icerik"] if section.get("__component") == "shared.icerik"
        for block in section["icerik"]
    ]
    cover = (row.get("oneCikanGorsel") or {}).get("url") or ""
    if cover.startswith("/uploads/"):
        cover = "https://prodweb.lg.mncdn.com/cms" + cover
    url = f"https://www.oyak.com.tr/haberler/{slug}"
    return Card(url, clean(row["baslik"]), stamp, image_url(url, [cover]), "\n\n".join(filter(None, paragraphs)))


def _card(slug: str, source: str, row: dict) -> Card:
    if slug == "oyak":
        return _oyak(row)
    content = None
    if slug == "dogan":
        link, title, stamp, cover = row["Url"], row["Name"], row["Date"], row.get("Thumbnail")
    elif slug == "alarko":
        link, title, stamp, cover = row["url"], row["name"], row["lastUpdated"], row.get("imageUrl")
    elif slug == "calik":
        fields = row["fields"]
        link, title, stamp = row["url"], fields.get("title") or row["name"], fields["date"]
        cover = fields.get("photo") or fields.get("list_photo")
        content = _fragment(fields["text"])
    else:
        link, title, stamp, cover = row["ButtonLink"], _fragment(row["Title"]), row["Date"], row.get("Image")
    url = urljoin(source, link)
    target = urlsplit(url)
    if not link or target.scheme != "https" or target.netloc != urlsplit(source).netloc or url == source:
        raise ValueError("Invalid news URL")
    return Card(target._replace(fragment="").geturl(), clean(title), published(stamp), image_url(source, [cover or ""]),
                content)


def _koc_sections(page: str, key: str) -> list:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    data = json.loads(tree.get_element_by_id("__NEXT_DATA__").text)
    return data["props"]["pageProps"]["initialReduxState"][key]["Sections"]


def koc_content(page: str) -> str:
    sections = _koc_sections(page, "MediaCenterGetNewsDetailPageData")
    return "\n\n".join(
        _fragment(section[field])
        for section in sections if section.get("ClassName") == "Koc.MediaGallery.Bottom"
        for field in ("Description", "GrayDescription", "SubDescription") if section.get(field)
    )


def parse_feed(slug: str, source: str, data: bytes | str) -> list[Card]:
    if slug == "koc":
        sections = _koc_sections(data, "MediaCenterGetListPageData")
        rows = [row for section in sections for folder in section.get("FolderItems") or []
                for row in folder.get("Folders") or [] if row.get("ClassName") == "Koc.LatestNewsPage"]
    else:
        key = {"oyak": "data", "dogan": "Items", "alarko": "news", "calik": "contents"}[slug]
        rows = json.loads(data)[key]
    cards = {}
    for row in rows:
        try:
            if slug == "alarko" and row.get("isVideo"):
                continue
            card = _card(slug, source, row)
            if not card.title or not card.published or (slug in {"oyak", "calik"} and not card.content):
                continue
            if card.url not in cards or cards[card.url].published < card.published:
                cards[card.url] = card
        except (ValueError, AttributeError, TypeError, KeyError, html.etree.ParserError):
            continue
    return sorted(cards.values(), key=lambda card: card.published, reverse=True)
