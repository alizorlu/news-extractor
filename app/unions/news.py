"""Union press releases, announcements and Memur-Sen's public news API."""

import json
import re
from datetime import datetime, timedelta, timezone
from html import unescape
from urllib.parse import quote

from lxml import html

from app.institutions import Reader
from app.institutions.feeds import download
from app.institutions.parsers import Card, Listing, body_text, clean, image_url, parse_listing, text
from app.models import InstitutionArticle


LISTINGS = {
    "hakis": Listing("//tr[td/a//h4]", "./td/a[contains(@href,'action=haber_detay')][.//h4]",
                     ".//h4/following-sibling::small[1]", ".//h4[1]"),
    "kamusen": Listing("//a[@class='news-card']", ".", ".//*[@class='news-footer']/span[1]", ".//h4"),
    "tisk": Listing("//div[contains(@class,'mb-50')][.//h3]",
                    "./a[starts-with(@href,'haber/') or starts-with(@href,'duyuru/')]", ".//p[@class='sub']", ".//h3"),
    "tummetal": Listing("//article", ".//h4[@class='post_title']/a", ".//ul[@class='post_meta']"),
    "egitimbirsen": Listing("//div[@class='ebs-news-card']", "./a", "(.//span)[1]", "(.//span)[2]"),
    "sagliksen": Listing("//td[span/small]", "./a[contains(@href,'/haber/')]", "./span/small"),
}

BODIES = {
    "hakis": "//div[contains(@class,'col-lg-12')][script[contains(.,'hakis_share_url')] or p[@class='MsoNormal']]/p",
    "kamusen": "//article//div[@class='news-body']",
    "tisk": "//div[@class='col-lg-8']//h2/following-sibling::div[1]",
    "tummetal": "//article//div[@class='post_caption']",
    "egitimbirsen": "//div[contains(@class,'news-content')]",
    "sagliksen": "//div[@class='news-content']",
}


def _memursen_cards(data: bytes) -> list[Card]:
    cards = {}
    for row in json.loads(data)["data"]["items"]:
        try:
            path, title = row["link"], clean(row["baslik"])
            if not title or not re.fullmatch(r"[\w-]+", path):
                continue
            url = "https://www.memursen.org.tr/" + path
            stamp = datetime.fromtimestamp(int(row["tarih"]), timezone(timedelta(hours=3))).replace(tzinfo=None)
            image = image_url(url, [row.get("resim") or "", row.get("resim2") or ""])
            cards.setdefault(url, Card(url, title, stamp, image))
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError, OSError):
            continue
    return sorted(cards.values(), key=lambda card: card.published, reverse=True)


def _detail(slug: str, card: Card, page: str | bytes) -> InstitutionArticle:
    parser = html.HTMLParser(no_network=True)
    image = card.image
    if slug == "memursen":
        item = json.loads(page)["data"]["item"]
        body = html.fragment_fromstring(unescape(item["detay"]), create_parent="div", parser=parser)
        content = body_text(body)
        lead = clean(unescape(item.get("ozet") or ""))
        if lead and content and not clean(content).startswith(lead):
            content = lead + "\n\n" + content
    else:
        tree = html.fromstring(page, parser=parser)
        if slug == "tummetal":
            for meta in tree.xpath("//article//ul[@class='post_meta']"):
                meta.drop_tree()
        bodies = tree.xpath(BODIES[slug])
        if slug == "hakis" and bodies and text(bodies[0]) == card.title:
            bodies = bodies[1:]
        content = "\n\n".join(filter(None, map(body_text, bodies)))
        content = content.removeprefix(card.title + "\n\n")
        image = image_url(card.url, tree.xpath("//meta[@property='og:image']/@content")) or image
    if not content or not card.published:
        raise ValueError("Missing union news text or publication date")
    return InstitutionArticle(title=card.title, publishDate=card.published.date(), content=content,
                              url=card.url, image=image)


async def list_cards(reader: Reader, source: str) -> list[Card]:
    if reader.slug == "memursen":
        data = await download(source, reader.settings, "application/json")
        return await reader._parse(_memursen_cards, data)
    return await reader._parse(parse_listing, reader.slug, source, await reader._html(source), LISTINGS[reader.slug])


async def article(reader: Reader, card: Card) -> InstitutionArticle:
    if reader.slug == "memursen":
        path = quote(card.url.rsplit("/", 1)[1])
        url = f"https://memursen.org.tr/api/haber_detay.php?lang=1&haber_id={path}"
        page = await download(url, reader.settings, "application/json")
    else:
        page = await reader._html(card.url)
    return await reader._parse(_detail, reader.slug, card, page)
