"""News and press releases from Türkiye's oil and gas companies."""

import asyncio
import json
import re
from dataclasses import replace
from urllib.parse import urljoin, urlsplit

from lxml import html

from app.institutions import Reader
from app.institutions.feeds import download
from app.institutions.parsers import Card, Listing, body_text, clean, image_url, parse_listing, published, text
from app.models import InstitutionArticle, UndatedArticle


LISTINGS = {
    "botas": Listing("//div[@class='haberler']/a", ".", ".//p/span", "./@title | .//h4"),
    # The headline links use HTTP; the image links are relative to the HTTPS listing.
    "tpao": Listing("//div[@class='home__news--box']", "./a", ".//*[@class='box__container--date']", ".//h5"),
    "tupras": Listing("//div[contains(@class,'c-news__item')]", "./a", ".//*[@class='c-news__date']",
                      ".//*[@class='c-news__title']"),
    "petrolofisi": Listing("//section[@class='article-module']//div[contains(@class,'box position-relative')]",
                           ".//a[starts-with(@href,'/haberler-ve-duyurular/')]", ".//*[contains(@class,'text-muted')]",
                           ".//h3"),
    "socar": Listing("//*[@id='pressNews']//div[@class='card']", ".//h6/a", ".//*[@id='blogDate']"),
}

BODIES = {
    "botas": "//div[contains(@class,'right_aln')]/p[not(@class='small')]",
    "tpao": "//div[@class='news__details--content']/p",
    "tupras": "//article[@class='press-bulletin']/div/*[self::h6 or self::p or self::ul]",
    "petrolofisi": "//div[contains(@class,'content-parts')]",
    "opet": "//article[@class='page-body']",
    "socar": "//*[@id='news']//*[contains(@class,'sub-container')]/*[@id='blogDate']/following-sibling::div[1]",
}


def _opet(source: str, data: bytes) -> list[Card]:
    # The public feed is in editorial order and supplies no publication dates.
    cards = {}
    for row in json.loads(data)["Items"]:
        if not isinstance(row, dict):
            continue
        path, title = row.get("DetailUrl"), row.get("Title")
        if not isinstance(path, str) or not re.fullmatch(r"/basin-bultenleri/[\w-]+/?", path):
            continue
        if isinstance(title, str) and clean(title):
            image = row.get("LargeImageUrl") or row.get("ImageUrl")
            url = urljoin(source, path)
            photo = image_url(url, [image]) if isinstance(image, str) else None
            cards.setdefault(url, Card(url, clean(title), None, photo))
    return list(cards.values())


def _detail(slug: str, card: Card, page: str) -> Card:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    bodies = tree.xpath(BODIES[slug])
    content = "\n\n".join(filter(None, map(body_text, bodies)))
    if not content:
        raise ValueError("Missing article body")
    if slug == "socar":
        container = bodies[0].getparent()
        headings = container.xpath(".//h2")
        card = replace(card, title=text(headings[0]) if headings else card.title,
                       published=published(text(container.get_element_by_id("blogDate"))) or card.published)
    images = tree.xpath("//*[@class='news__details--image']//img/@src | "
                        "//*[@id='news']//*[contains(@class,'sub-container')]//img/@src")
    return replace(card, content=content, image=card.image or image_url(card.url, images))


async def _read_card(reader: Reader, card: Card) -> Card:
    return await reader._parse(_detail, reader.slug, card, await reader._html(card.url))


async def list_cards(reader: Reader, source: str) -> list[Card]:
    if reader.slug == "opet":
        data = await download(urljoin(source, "/api/newsbulletin"), reader.settings, "application/json")
        return await reader._parse(_opet, source, data)
    cards = await reader._parse(parse_listing, reader.slug, source, await reader._html(source), LISTINGS[reader.slug])
    # SOCAR sometimes re-lists older releases under the same date. Check the
    # leading pair against their detail dates before breaking a tie at the cutoff.
    if reader.slug == "socar" and len(cards) > 2 and cards[1].published == cards[2].published:
        candidates = [c for c in cards[:2] if not urlsplit(c.url).path.lower().endswith(".pdf")]
        checked = await asyncio.gather(*(_read_card(reader, c) for c in candidates), return_exceptions=True)
        by_url = {c.url: c for c in checked if isinstance(c, Card)}
        cards = sorted((by_url.get(c.url, c) for c in cards), key=lambda c: c.published, reverse=True)
    return cards


async def article(reader: Reader, card: Card) -> InstitutionArticle:
    card = await _read_card(reader, card)
    model = UndatedArticle if reader.slug == "opet" else InstitutionArticle
    return model(title=card.title, url=card.url, publishDate=card.published.date() if card.published else None,
                 image=card.image, content=card.content)
