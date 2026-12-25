"""Public energy listings: three shared Next.js sites, TEDAŞ and EPİAŞ."""

import json
import re
from urllib.parse import urljoin, urlsplit

from lxml import html

from app.institutions import Reader
from app.institutions.parsers import Card, Listing, body_text, clean, image_url, parse_listing, published, text
from app.models import InstitutionArticle


LISTINGS = {
    "tedas": Listing("//a[contains(@href,'/Details/')]", ".", ".//strong[@class='description']",
                     ".//p[contains(@class,'description')]"),
    "epias": Listing("//div[@class='haber-list-item']", ".//p[@class='haber-title']/a",
                     ".//p[@class='haber-date']"),
}


def _next_cards(source: str, page: str) -> list[Card]:
    # The rendered news tiles omit dates. The public page data includes both
    # publish_at and the full HTML, even for articles shared across categories.
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    props = json.loads(tree.get_element_by_id("__NEXT_DATA__").text)["props"]["pageProps"]
    cards = {}
    for row in props["payload"]["data"]:
        try:
            title, stamp = clean(row["title"]), published(row["publish_at"])
            if not title or not stamp or not row.get("public", True) or not row.get("active", True):
                continue
            meta = row["meta"]
            if meta.get("link"):
                target = urlsplit(urljoin(source, meta["link"].strip()))
                if target.scheme != "https" or target.netloc != urlsplit(source).netloc:
                    continue
                url = target._replace(fragment="").geturl()
            elif re.fullmatch(r"[\w-]+", row["slug"]):
                url = f"{source}/{row['slug']}"
            else:
                continue
            if url == source or url in cards:
                continue
            body = html.fragment_fromstring(meta.get("content") or "", create_parent="div")
            images = [f"https://{urlsplit(source).netloc.replace('www.', 'webim.')}/file/{m['slug']}"
                      for m in row.get("media", []) if m.get("type") == "image" and re.fullmatch(r"[\w-]+", m["slug"])]
            cards[url] = Card(url, title, stamp, image_url(url, images), body_text(body))
        except (AttributeError, KeyError, TypeError, ValueError, html.etree.ParserError):
            continue
    return sorted(cards.values(), key=lambda card: card.published, reverse=True)


async def list_cards(reader: Reader, source: str) -> list[Card]:
    page = await reader._html(source)
    if reader.slug in LISTINGS:
        return await reader._parse(parse_listing, reader.slug, source, page, LISTINGS[reader.slug])
    return await reader._parse(_next_cards, source, page)


def _detail(slug: str, card: Card, page: str) -> InstitutionArticle:
    if not card.published:
        raise ValueError("Missing publication date")
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    images = tree.xpath("//meta[@property='og:image']/@content")
    source = None
    if slug in LISTINGS:
        nodes = tree.find_class("resim-yazi" if slug == "tedas" else "duyuru")
        if not nodes:
            raise ValueError("Missing energy article")
        body = nodes[0]
        for extra in body.xpath("./*[@class='st-iconbox-title'] | .//a[i[contains(@class,'fa-download')]]"):
            extra.drop_tree()
        content = body_text(body)
        images += body.xpath(".//img/@src")
    else:
        # A TEİAŞ announcement can consist solely of attachment labels. Do
        # not follow its cross-origin webim download or claim to have read it.
        props = json.loads(tree.get_element_by_id("__NEXT_DATA__").text)["props"]["pageProps"]
        content = body_text(html.fragment_fromstring(props["item"]["meta"].get("content") or "", create_parent="div"))
        if not content:
            content = "\n\n".join(text(n) for n in tree.xpath("//main//table//th[@scope='row']"))
            source = "listing_only"
    if not content:
        raise ValueError("Empty energy article")
    images.append(card.image or "")
    image = image_url(card.url, [v for v in images if not v.lower().endswith((".pdf", "/default.jpg"))])
    return InstitutionArticle(title=card.title, publishDate=card.published.date(), url=card.url,
                              image=image, content=content, contentSource=source)


async def article(reader: Reader, card: Card) -> InstitutionArticle:
    return await reader._parse(_detail, reader.slug, card, await reader._html(card.url))
