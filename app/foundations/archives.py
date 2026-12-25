"""TEMA press and news lists, and the İstanbul Film Festival archive."""

import json
import re
from datetime import datetime
from urllib.parse import urljoin

from lxml import html

from app.institutions import Reader
from app.institutions.parsers import Card, Listing, body_text, clean, image_url, parse_listing, text
from app.models import InstitutionArticle


TEMA = Listing("//div[@class='news']/a[@class='box']", ".", ".//div[@class='date']", ".//div[@class='text font']")


def _iksv(source: str, page: str) -> list[Card]:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    cards = {}
    # The archive embeds flat JS objects with trailing commas. Decode each
    # separately so that a malformed older entry cannot hide newer articles.
    for script in tree.xpath("//script[contains(.,'portletData')]"):
        for record in re.findall(r"\{[^{}]+\}", script.text or ""):
            try:
                item = json.loads(re.sub(r",\s*}$", "}", record))
                if not re.fullmatch(r"/tr/haberler/[\w-]+/?", item["url"]):
                    continue
                url = urljoin(source, item["url"])
                stamp = datetime.strptime(item["date1"], "%d.%m.%Y %H:%M:%S")
                title = clean(item["headline"])
                if title:
                    cards.setdefault(url, Card(url, title, stamp))
            except (ValueError, TypeError, KeyError, AttributeError):
                continue
    return sorted(cards.values(), key=lambda card: card.published, reverse=True)


async def list_cards(reader: Reader, source: str) -> list[Card]:
    page = await reader._html(source)
    if reader.slug == "iksv":
        return await reader._parse(_iksv, source, page)
    return await reader._parse(parse_listing, reader.slug, source, page, TEMA)


def _detail(slug: str, card: Card, page: str) -> InstitutionArticle:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    if slug == "iksv":
        bodies = tree.xpath("//div[@class='row dfc']/div[contains(concat(' ',@class,' '),' text ')]")
    else:
        bodies = tree.xpath("//div[@class='content-item']/div[@class='font']")
    # Both sites truncate titles in their archives. İKSV's og:image is a logo.
    title = next((text(node) for node in tree.xpath("//h1[normalize-space()]") if text(node)), card.title)
    content = "\n\n".join(filter(None, map(body_text, bodies)))
    if not content or not card.published:
        raise ValueError("Missing article text or date")
    images = [src for node in bodies for src in node.xpath(".//img/@src")]
    return InstitutionArticle(title=title, publishDate=card.published.date(), content=content, url=card.url,
                              image=card.image or image_url(card.url, images))


async def article(reader: Reader, card: Card) -> InstitutionArticle:
    return await reader._parse(_detail, reader.slug, card, await reader._html(card.url))
