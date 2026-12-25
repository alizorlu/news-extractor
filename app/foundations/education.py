"""Education foundations' announcements, news and press releases."""

import json
from datetime import datetime
from urllib.parse import urljoin, urlsplit

from lxml import etree, html

from app.institutions import Reader
from app.institutions.feeds import download
from app.institutions.parsers import Card, Listing, body_text, clean, image_url, parse_listing, published
from app.models import InstitutionArticle, UndatedArticle


LISTINGS = {
    "tev": Listing("//div[@class='row news-card']", "./a[contains(@class,'more-button')]",
                   ".//p[@class='time']", ".//h5"),
    "tegv": Listing("//div[div[@class='description']/h4/a]", "./div[@class='description']/h4/a",
                    ".//span[@class='date']"),
    # Koç gives only the archive order. Dates in the sidebar belong to other events.
    "koc": Listing("//div[@class='mainhaber']/a[contains(@href,'haber_detay.aspx?')]",
                   ".", "", "./p[@class='haberbaslikalt']"),
}

BODIES = {
    "tev": "//div[@class='col-md pt-5 pt-md-0']/div[@class='row']/div[@class='col-md-12']",
    "tegv": "//div[contains(@class,'type-content')]//div[@class='content']/div[contains(@class,'bg-white')]",
    "koc": "//div[@class='maincizgi2ic']",
}


def _press_releases(source: str, data: bytes) -> list[Card]:
    cards = {}
    for row in json.loads(data)["contents"]:
        try:
            target = urlsplit(urljoin(source, row["url"]))
            if target.scheme != "https" or target.netloc != urlsplit(source).netloc:
                continue
            url = target._replace(fragment="").geturl()
            if url == source or url in cards:
                continue
            fields = row["fields"]
            title = clean(fields["baslik"])
            stamp = published(fields.get("tarih") or "")
            body = html.fragment_fromstring(fields["icerik"], create_parent="div",
                                            parser=html.HTMLParser(no_network=True))
            content = body_text(body)
            if title and content:
                image = image_url(source, [fields.get("resim") or ""])
                cards[url] = Card(url, title, stamp, image, content)
        except (KeyError, TypeError, AttributeError, ValueError, etree.ParserError):
            continue
    return sorted(cards.values(), key=lambda card: card.published or datetime.min, reverse=True)


async def list_cards(reader: Reader, source: str) -> list[Card]:
    if reader.slug == "sabancivakfi":
        # The JS archive's first page already contains the full press releases.
        payload = {"systemName": "basinbultenleri", "tenantId": 56, "languageId": 1, "pageSize": 12}
        data = await download(urljoin(source, "/api/content/CategoryItems"), reader.settings,
                              "application/json", payload=payload)
        return await reader._parse(_press_releases, source, data)
    return await reader._parse(parse_listing, reader.slug, source, await reader._html(source), LISTINGS[reader.slug])


def _detail(slug: str, card: Card, page: str) -> InstitutionArticle:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    bodies = tree.xpath(BODIES[slug])
    if slug == "koc":
        for body in bodies:
            for heading in body.xpath("./p[@class='icbaslik']"):
                heading.drop_tree()
    content = "\n\n".join(filter(None, map(body_text, bodies)))
    if not content:
        raise ValueError("Missing article body")
    images = tree.xpath("//meta[@property='og:image']/@content")
    images += [src for body in bodies for src in body.xpath(".//img/@src")]
    # TEV's listing pictures are clock and navigation icons.
    if slug != "tev" and card.image:
        images.append(card.image)
    model = InstitutionArticle if card.published else UndatedArticle
    return model(title=card.title, publishDate=card.published.date() if card.published else None,
                 content=content, url=card.url, image=image_url(card.url, images))


async def article(reader: Reader, card: Card) -> InstitutionArticle:
    if card.content and not card.published:
        return UndatedArticle(title=card.title, publishDate=None, content=card.content,
                              url=card.url, image=card.image)
    return await reader._parse(_detail, reader.slug, card, await reader._html(card.url))
