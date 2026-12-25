"""Regional chambers' news and announcements."""

import json
import re

from lxml import etree, html

from app.institutions import Reader
from app.institutions.feeds import download
from app.institutions.parsers import Card, Listing, body_text, clean, image_url, parse_listing, published, text
from app.models import InstitutionArticle, UndatedArticle


LISTINGS = {
    "ato": Listing("//div[@class='post-list-grid']/a", ".", ".//*[contains(@class,' date ')]",
                   ".//*[contains(@class,'-card-title')]"),
    "aso": Listing("//div[contains(@class,'icon-box-content')]/ancestor::div[starts-with(@class,'row')][1]",
                   ".//div[contains(@class,'icon-box-content')]/a", "", ".//h5"),
    "aso_notices": Listing("//div[contains(@class,'icon-box-content')]", "./a",
                           "./span[i[contains(@class,'fa-calendar')]]", "./h5"),
    "ebso_table": Listing("//tr[td/@data-order]", "./td/a", "./td[@data-order]"),
    # ASO news and EBSO's leading cards are newest first; only details give a full date.
    "ebso": Listing("//a[div[@class='news_card']]", ".", "", ".//*[@class='newsContent']/span"),
}

BODIES = {
    "ato": "//div[@class='subpage-content']//div[@class='content']",
    "aso": "//section[@class='section-content']/div[contains(@class,'text-justify')]/div[@class='row']"
           "/div[@class='col-md-12'][1]",
    "ebso": "//div[@class='news_text']/div[@class='news_date']/following-sibling::div[1]",
}

DATES = {
    "aso": "//div[contains(@class,'breadcrumb')]/following-sibling::span[1]",
    "ebso": "//div[@class='news_text']/div[@class='news_date']",
}


def _kto_rows(page: str):
    # The modal and its permalink both use the same JSON embedded in the listing.
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    for script in tree.xpath("//script[@type='application/json' and starts-with(@id,'haber-data-')]"):
        try:
            yield json.loads(script.text or "")
        except ValueError:
            continue


def _embedded(slug: str, source: str, data: str | bytes) -> list[Card]:
    rows = _kto_rows(data) if slug == "kto" else json.loads(data)["notices"]["data"]
    cards = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            if slug == "kto":
                path, title, date = row["slug"], row["baslik"], row["tarih"]
                content, photo = row["icerik"], row.get("kapak")
            else:
                path, title = row["slug_tr"], row["header_tr"]
                date = row.get("publish_date") or row["date_notice"]
                content, photo = row["content_tr"], row.get("cover_photo")
            if not re.fullmatch(r"[\w-]+", path):
                continue
            url = source + ("?haber=" if slug == "kto" else "/") + path
            stamp = published(date)
            body = html.fragment_fromstring(content, create_parent="div", parser=html.HTMLParser(no_network=True))
            content = body_text(body)
            if clean(title) and stamp and content:
                image = image_url(source, [photo]) if isinstance(photo, str) else None
                cards.setdefault(url, Card(url, clean(title), stamp, image, content))
        except (KeyError, ValueError, TypeError, AttributeError, etree.ParserError):
            continue
    return sorted(cards.values(), key=lambda card: card.published, reverse=True)


async def list_cards(reader: Reader, source: str) -> list[Card]:
    if reader.slug == "izto":
        category = source.rsplit("/", 1)[1]
        url = f"https://api.izto.org.tr/api/web/notice_categories/{category}?page=1"
        return await reader._parse(_embedded, reader.slug, source, await download(url, reader.settings, "application/json"))
    page = await reader._html(source)
    if reader.slug == "kto":
        return await reader._parse(_embedded, reader.slug, source, page)
    rule = reader.slug
    if rule == "aso" and source.endswith("/duyurular"):
        rule = "aso_notices"
    elif rule == "ebso" and source.endswith("/diger-haberler"):
        rule = "ebso_table"
    return await reader._parse(parse_listing, reader.slug, source, page, LISTINGS[rule])


def _detail(slug: str, card: Card, page: str) -> InstitutionArticle:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    dates = tree.xpath(DATES[slug]) if slug in DATES else []
    stamp = (published(text(dates[0])) if dates else None) or card.published
    bodies = tree.xpath(BODIES[slug])
    content = "\n\n".join(filter(None, map(body_text, bodies)))
    if slug == "aso":
        content = content.removeprefix(card.title + "\n\n")
    if not content:
        raise ValueError("Missing article body")
    images = tree.xpath("//meta[@property='og:image']/@content") + [card.image or ""]
    images += [src for node in bodies for src in node.xpath(".//img/@src")]
    images = [src for src in images if "ebso-logo" not in src and "ato-paylasim-gorseli" not in src]
    model = InstitutionArticle if stamp else UndatedArticle
    return model(title=card.title, publishDate=stamp.date() if stamp else None, url=card.url,
                 content=content, image=image_url(card.url, images))


async def article(reader: Reader, card: Card) -> InstitutionArticle:
    return await reader._parse(_detail, reader.slug, card, await reader._html(card.url))
