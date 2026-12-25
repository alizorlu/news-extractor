"""News and announcements from Turkish business associations and Istanbul chambers."""

from lxml import html

from app.institutions import Reader
from app.institutions.parsers import Card, Listing, body_text, image_url, parse_listing
from app.models import InstitutionArticle


LISTINGS = {
    "tobb": Listing("//table[@class='archive-table']//tr", "./td[em]/a[contains(@href,'lst=Haberler')]", "./td/em"),
    "deik": Listing("//div[@class='entry-c']", "./div[@class='entry-title']/a", "./ul[@class='entry-meta']/li"),
    "tim": Listing("//div[@class='list-news']/a", ".", ".//div[@class='date']", ".//div[@class='card-title']"),
    "tusiad": Listing("//div[contains(@class,'catItemView')]", ".//*[contains(@class,'catItemTitle')]/a",
                      ".//*[contains(@class,'catItemDateCreated')] | .//time"),
    "musiad": Listing("//section[@aria-label='Duyurular']//li/a[starts-with(@href,'/tr/haberler/')]",
                      ".", ".//p/following-sibling::span[1]", ".//p"),
    "ito": Listing("//a[@class='list-box' or @class='announcements-box']", ".", "./article/time", "./article/h4"),
    "iso": Listing("//ul[@class='content-list']/li", "./div[@class='list-content']/a",
                   ".//li[@class='list-item-date']", ".//h2"),
}

BODIES = {
    # TOBB places the lead and the rest of the story in sibling divs.
    "tobb": "//*[@id='subpage-content']/div",
    "deik": "//section[@id='content']/div/*[self::p or self::ul or self::ol or self::h3 or self::h4]",
    "tim": "//article//div[@class='page-text']",
    "tusiad": "//div[@class='itemIntroText' or @class='itemFullText']",
    "musiad": "//article//div[contains(@class,'article-body')]",
    "ito": "//article/div[contains(@class,'searchContent')]",
    "iso": "//*[@id='article-text']",
}


def _detail(slug: str, card: Card, page: str) -> InstitutionArticle:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    if slug == "tobb":
        for stamp in tree.xpath("//*[@id='subpage-content']/div[1]/p[1][b]"):
            stamp.drop_tree()
    elif slug == "iso":
        for node in tree.xpath("//*[@id='article-text']/h2[1] | //*[@id='article-info']"):
            node.drop_tree()
    images = []
    if slug in {"ito", "musiad", "tusiad"}:
        images = tree.xpath("//meta[@property='og:image' and not(contains(@content,'ito-logo'))]/@content")
    parts = []
    for node in tree.xpath(BODIES[slug]):
        if part := body_text(node):
            parts.append(part)
        images.extend(node.xpath(".//img/@src"))
    if not parts or not card.published:
        raise ValueError("Missing article body or publication date")
    # MÜSİAD uses a generic megaphone icon on every listing card.
    photo = image_url(card.url, images) or (card.image if slug != "musiad" else None)
    if photo:
        photo = photo.replace(" ", "%20")
    return InstitutionArticle(title=card.title, url=card.url, publishDate=card.published.date(),
                              image=photo, content="\n\n".join(dict.fromkeys(parts)))


async def list_cards(reader: Reader, source: str) -> list[Card]:
    return await reader._parse(parse_listing, reader.slug, source, await reader._html(source), LISTINGS[reader.slug])


async def article(reader: Reader, card: Card) -> InstitutionArticle:
    return await reader._parse(_detail, reader.slug, card, await reader._html(card.url))
