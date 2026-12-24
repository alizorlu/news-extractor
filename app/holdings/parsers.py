"""Listing and detail templates for holding company websites."""

import re
from datetime import datetime

from lxml import html

from app.institutions.parsers import Card, Listing, body_text, image_url, parse_listing, published
from app.models import InstitutionArticle
from .feeds import koc_content


LISTINGS = {
    "anadolugrubu": Listing("//div[contains(@class,'news-list-item')]", ".//a", ".//time", ".//h5"),
    "sabancı": Listing("//*[@id='press-releases-list']//div[@class='itemSearchContainer']",
                       ".//a[@class='product-item']", ".//div[@class='date']", ".//a/@data-name"),
    "yıldız": Listing("//div[contains(@class,' e-loop-item ')]", ".//a[@href]",
                      "(.//div[contains(@class,'elementor-widget-text-editor')])[1]",
                      ".//div[contains(@class,'buttonText')]"),
    "borusan": Listing("//li[@class='mediaNewsItem']/a", ".", ".//div[@class='breadCrumb']",
                       ".//p[@class='mediaNewsItemTitle']"),
    "enka": Listing("//a[contains(@class,'card--news')]", ".", ".//time", ".//h3"),
    "kibar": Listing("//ul[@class='news-list']/li/a", ".", ".//time", ".//h3"),
    "tekfen": Listing("//a[@class='news-rect__link']", ".", ".//span[@class='news-rect__date']", ".//h3"),
    "ronesans": Listing("//section[@class='news']//a[@class='box']", ".", ".//div[@class='date']", ".//h3"),
    "sanko": Listing("//div[@class='comp-29-card']/a", ".", ".//div[@class='date']", ".//h3"),
    "yasar": Listing("//div[@class='mediaList']//a", ".", ".//div[@class='date']", ".//div[@class='title']"),
}

BODIES = {
    "anadolugrubu": "//section[@class='news-detail']//*[contains(@class,'basic-white-box')]",
    "sabancı": "//div[@class='detail-container']//div[@class='detail-text']",
    "yıldız": "//div[contains(@class,'elementor-widget-theme-post-content')]",
    "borusan": "//div[@class='pageTxt']",
    "enka": "//article//div[@class='entry-content']",
    "kibar": "//div[@class='page-description']",
    "tekfen": "//div[@class='news-single__content']",
    "alarko": "//main//div[@class='uk-width-5-6@m']",
    "dogan": "//section[contains(@class,'_secondaryText')]//div[contains(@class,'_txt')]",
    "ronesans": "//section[@class='news-detail']//div[@class='content']",
    "sanko": "//div[@class='comp-31-main']/div[contains(@class,'content')]",
    "yasar": "//div[contains(@class,'leftContainer') and contains(@class,'detailContent')]",
}

MONTH_ONLY = {"borusan", "kibar"}


def _month(value: str) -> datetime | None:
    # The day is used only for sorting; equal months retain the publisher's order.
    return published(f"1 {value}")


def _tekfen_date(value: str) -> datetime | None:
    return published(re.sub(r"^(\w+) (\d{1,2}), (\d{4})$", r"\2 \1 \3", value))


def parse_holding_listing(slug: str, source: str, page: str) -> list[Card]:
    parse_date = _month if slug in MONTH_ONLY else _tekfen_date if slug == "tekfen" else published
    return parse_listing(slug, source, page, LISTINGS[slug], parse_date)


def parse_holding_detail(slug: str, card: Card, page: str) -> InstitutionArticle:
    if not card.published:
        raise ValueError("Missing publication date")
    date = card.published.strftime("%Y-%m") if slug in MONTH_ONLY else card.published.date()
    image = card.image
    if slug == "koc":
        content = koc_content(page)
    else:
        tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
        bodies = tree.xpath(BODIES[slug])
        if not bodies:
            raise ValueError("Missing article body")
        body = bodies[0]
        for node in body.xpath(
            "./h1 | ./h2[contains(@class,'c-blue')] | ./p[contains(@class,'mt-100')] | "
            "./div[@class='breadCrumbContainer' or @class='pageCommentFormContainer' or "
            "@class='detailSocialMediaContainer' or @class='share-detail']"
        ):
            node.drop_tree()
        if slug in {"anadolugrubu", "ronesans", "yıldız", "sanko"}:
            image = image_url(card.url, tree.xpath("//meta[@property='og:image']/@content")) or image
        image = image or image_url(card.url, body.xpath(".//img/@data-src | .//img/@src"))
        content = body_text(body)
        if slug in {"anadolugrubu", "ronesans"}:
            intro = tree.xpath("//section[@class='news-detail']//p[contains(@class,'summary')] | "
                               "//section[@class='news-detail']//div[@class='intro']/div[@class='desc']")
            if intro and (lead := body_text(intro[0])) and not content.startswith(lead):
                content = f"{lead}\n\n{content}".strip()
    content = content.lstrip("\ufeff").strip()
    if not content:
        raise ValueError("Missing article content")
    return InstitutionArticle(title=card.title, publishDate=date, content=content, image=image, url=card.url)
