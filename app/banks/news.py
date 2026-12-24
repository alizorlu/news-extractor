"""Ziraat press releases and announcements, and Halkbank news."""

import re
from dataclasses import replace
from urllib.parse import urlsplit

from lxml import html

from app.institutions import Reader
from app.institutions.parsers import Card, Listing, body_text, image_url, parse_listing
from app.models import BankArticle, BankNews
from .catalog import BANKS


PRESS = Listing("//ul[@class='list-document']//a[@class='pdf']", ".", ".")
ANNOUNCEMENTS = Listing("(//div[@class='tab-content'])[1]//div[@class='list-box-item']/a", ".", "",
                        ".//span[@class='title']")
HALKBANK = Listing("//div[contains(@class,'teaser--announcement-list')]", ".//h2/a",
                   ".//div[@class='cmp-teaser__pretitle']")


def bank_listing(slug: str, source: str, page: str) -> list[Card]:
    if slug == "halkbank":
        return parse_listing(slug, source, page, HALKBANK)
    if source == BANKS["ziraat"].sources[0]:
        cards = parse_listing(slug, source, page, PRESS)
        return [replace(card, title=re.sub(r"^\d{1,2}\.\d{1,2}\.\d{4}\s*[-–]\s*", "", card.title))
                for card in cards if urlsplit(card.url).path.lower().endswith(".pdf")]
    # The current tab is in editorial order. Dates in the body are payment dates, not publication dates.
    return parse_listing(slug, source, page, ANNOUNCEMENTS)


def bank_detail(slug: str, card: Card, page: str) -> BankArticle:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    if slug == "halkbank":
        bodies = tree.xpath("//div[contains(@class,'text--w100')]/div[@class='cmp-text']")
        images = tree.xpath("//*[contains(@class,'container--subpage')]//img[@class='cmp-image__image']/@data-src")
    else:
        bodies = tree.xpath("//div[@class='ms-rtestate-field' and contains(@id,'RichHtmlField')]")
        images = [src for node in bodies for src in node.xpath(".//img/@src")]
    for node in bodies:
        for cell in node.xpath(".//td | .//th"):
            cell.tail = " " + (cell.tail or "")
    content = "\n\n".join(filter(None, (body_text(node) for node in bodies)))
    if not content:
        raise ValueError("Missing announcement body")
    return BankArticle(title=card.title, publishDate=card.published.date() if card.published else None,
                       content=content, url=card.url, image=image_url(card.url, images) or card.image)


class BankReader(Reader):
    catalog = BANKS
    response_model = BankNews

    async def _list(self, source: str) -> list[Card]:
        return await self._parse(bank_listing, self.slug, source, await self._html(source))

    async def _article(self, card: Card) -> BankArticle:
        if urlsplit(card.url).path.lower().endswith(".pdf"):
            article = await super()._article(card)
            return BankArticle.model_validate(article, from_attributes=True)
        return await self._parse(bank_detail, self.slug, card, await self._html(card.url))
