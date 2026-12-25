"""HTML news and announcement archives of labor and education unions."""

from lxml import html

from app.institutions import Reader
from app.institutions.parsers import Card, Listing, body_text, image_url, parse_listing
from app.models import InstitutionArticle


LISTINGS = {
    "turkis": Listing("//article | //div[contains(@class,'td_module_wrap')]",
                      ".//*[contains(@class,'entry-title')]/a",
                      ".//time[contains(@class,'published') or not(contains(@class,'updated'))]"),
    "disk": Listing("//div[@class='homepost']", ".//h2/a", ".//*[@class='post-meta']"),
    "kesk": Listing("//main//article", ".//h2/a", ".//h2/preceding-sibling::p[1]"),
    "turkegitimsen": Listing("//a[contains(@class,'card-interactive')]", ".",
                             ".//div[contains(@class,'mt-auto')]/span[last()]", ".//h3"),
    # The featured press release can be months older than the regular cards.
    "egitimsen": Listing("//article[@class='es-kart' or @class='es-one-cikan']",
                         ".//h2/a | .//h3/a", ".//time"),
    "egitimis": Listing("//a[.//h4[@class='haber-title']]", ".", ".//*[@class='haber-date']", ".//h4"),
    "birlesikkamuis": Listing("//a[@class='card']", ".", ".//*[@class='card-date']", ".//h3[@class='card-title']"),
}

BODIES = {
    "turkis": "//div[contains(@class,'entry-content') or contains(@class,'td-post-content')]",
    # DİSK puts the text, social embeds and share controls in the same wrapper.
    "disk": "//*[@id='middle']/div[starts-with(@id,'post-')]/*[self::p or self::h2 or self::h3 or "
            "self::ul or self::ol or self::blockquote[not(starts-with(@class,'twitter-'))]]",
    "kesk": "//article//div[@class='content-body']",
    "turkegitimsen": "//article/p | //article/div[contains(@class,'prose-content')]",
    "egitimsen": "//div[@class='es-metin']",
    "egitimis": "//div[contains(@class,'haber-metin')]",
    "birlesikkamuis": "//*[@id='articleText']",
}


def _detail(slug: str, card: Card, page: str) -> InstitutionArticle:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    bodies = tree.xpath(BODIES[slug])
    content = "\n\n".join(filter(None, map(body_text, bodies)))
    if not content or not card.published:
        raise ValueError("Missing article body or publication date")
    images = tree.xpath("//meta[@property='og:image']/@content[not(contains(.,'/images/tes-logo.png'))]")
    image = image_url(card.url, images) or card.image
    if not image:
        image = image_url(card.url, [src for body in bodies for src in body.xpath(".//img/@src")])
    return InstitutionArticle(title=card.title, url=card.url, publishDate=card.published.date(),
                              content=content, image=image)


async def list_cards(reader: Reader, source: str) -> list[Card]:
    return await reader._parse(parse_listing, reader.slug, source, await reader._html(source), LISTINGS[reader.slug])


async def article(reader: Reader, card: Card) -> InstitutionArticle:
    return await reader._parse(_detail, reader.slug, card, await reader._html(card.url))
