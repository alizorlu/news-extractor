"""LÖSEV, Mehmetçik, TDV and İHH news and announcements."""

from dataclasses import replace
from datetime import datetime

from lxml import html

from app.institutions import Reader
from app.institutions.parsers import Card, Listing, body_text, image_url, parse_listing, published
from app.models import InstitutionArticle, UndatedArticle


LISTINGS = {
    "losev": Listing("//div[div/a[h2 and starts-with(@href,'/duyurular/')]]", "./div/a[h2]",
                     ".//a/div[img[@alt='calendar']]/span"),
    "mehmetcik": Listing("//a[@class='item']", ".", ".//div[@class='date']", ".//h3"),
    # Keep the author's avatar outside the image search.
    "tdv": Listing("//article//div[@class='post-header']", ".//h3/a", "../div[@class='grav-wrap']//span"),
    # İHH repeats each link around its image and title. The title precedes the lead.
    "ihh": Listing("//div[div/a[starts-with(@href,'/haber/') and div]]",
                   "./div/a[starts-with(@href,'/haber/') and div]", "./div[last()]/div[last()]",
                   summary="./div/a[div]/following-sibling::div[1]"),
}

BODIES = {
    "losev": "//div[contains(concat(' ',normalize-space(@class),' '),' ck-content ')]",
    "mehmetcik": "//div[@class='content']/div[@class='site-desc']",
    "tdv": "//article//div[@class='content-inner']",
    "ihh": "//main//div[contains(concat(' ',normalize-space(@class),' '),' HtmlView ')]",
}


def _losev_date(value: str) -> datetime | None:
    # The archive includes a time, which can distinguish same-day announcements.
    if ":" in value:
        return datetime.strptime(value, "%d.%m.%Y %H:%M")
    return published(value)


def _listing(slug: str, source: str, page: str) -> list[Card]:
    rule = LISTINGS[slug]
    cards = parse_listing(slug, source, page, rule, _losev_date if slug == "losev" else published)
    if len(cards) < 2:
        # Keep undated entries in archive order behind reliably dated cards.
        seen = {card.url for card in cards}
        undated = parse_listing(slug, source, page, replace(rule, date=""))
        cards.extend(card for card in undated if card.url not in seen)
    return cards


async def list_cards(reader: Reader, source: str) -> list[Card]:
    return await reader._parse(_listing, reader.slug, source, await reader._html(source))


def _detail(slug: str, card: Card, page: str) -> InstitutionArticle:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    bodies = tree.xpath(BODIES[slug])
    for body in bodies:
        for name in ("footer-cta-grid", "tdv-wpcode-bar", "gallery", "relpost-thumb-wrapper"):
            for node in body.find_class(name):
                node.drop_tree()
    content = "\n\n".join(filter(None, map(body_text, bodies)))
    if not content:
        raise ValueError("Missing article body")
    if card.summary and not content.startswith(card.summary):
        content = card.summary + "\n\n" + content
    stamp = card.published
    if not stamp:
        try:
            stamp = published(tree.xpath("string(//meta[@property='article:published_time']/@content)"))
        except ValueError:
            pass
    images = tree.xpath("//meta[@property='og:image']/@content") + [card.image or ""]
    images += [src for node in bodies for src in node.xpath(".//img/@src")]
    model = InstitutionArticle if stamp else UndatedArticle
    return model(title=card.title, publishDate=stamp.date() if stamp else None, url=card.url,
                 content=content, image=image_url(card.url, images))


async def article(reader: Reader, card: Card) -> InstitutionArticle:
    return await reader._parse(_detail, reader.slug, card, await reader._html(card.url))
