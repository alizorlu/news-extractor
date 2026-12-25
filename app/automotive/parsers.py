"""Official automotive news lists, article bodies and Doğuş Oto's public feed."""

import json
import re
from urllib.parse import urlsplit

from lxml import html

from app.institutions.parsers import Card, Listing, body_text, clean, image_url, parse_listing, published, text
from app.models import InstitutionArticle


LISTINGS = {
    "fordotosan": Listing("//a[.//h3 and .//p[@class='date']]", ".", ".//p[@class='date']", ".//h3"),
    "tofas": Listing("//a[starts-with(@href,'/basin-bulteni/')]", ".", "./span", ".//h3"),
    "oyak-renault": Listing("//article", ".//h3/a", ".//p[contains(@class,'pr__meta')]/span[1]"),
    "hyundai": Listing("//tr", ".//a[contains(@href,'/haber-merkezi/')]", "./td[2]"),
    # Isuzu lists newest first and only displays the date on detail pages.
    "anadoluisuzu": Listing("//li[@class='newsItem']", ".//a[starts-with(@href,'/haber/')]", "", ".//h3"),
    "karsan": Listing("//div[contains(@class,'news-list')]/div", ".//h6[@class='news-title']/a",
                      ".//div[@class='date']"),
}

DETAIL_PATHS = {
    "fordotosan": r"/tr/medya/basin-kitleri/[\w-]+",
    "tofas": r"/basin-bulteni/[\w-]+/[\w-]+",
    "oyak-renault": r"/basin-odasi/[\w-]+",
    "hyundai": r"/tr/tr/hyundai-hakkinda/haber-merkezi/[\w-]+\.html",
    "anadoluisuzu": r"/haber/\d+",
    "karsan": r"/tr/basin-odasi/guncel-haberler/[\w-]+",
}

BODIES = {
    "fordotosan": "//div[@class='content-text']",
    "tofas": "//article//div[contains(@class,'space-y-4')][p]",
    "oyak-renault": "//div[contains(@class,'bd__body')]",
    "hyundai": "//main//div[@class='c-rte--content']",
    "anadoluisuzu": "//div[@class='newsDetail']//*[contains(@class,'article-excerpt')"
                    " or contains(@class,'article-content')]",
    "karsan": "//section[@id='news-detail']//div[contains(@class,'read-time-content')]",
}

IMAGE_HOSTS = {"tofas": "tofas.com.tr", "anadoluisuzu": "services.isuzu.com.tr", "karsan": "cdn.karsan.com"}


def parse_automotive_listing(slug: str, source: str, page: str) -> list[Card]:
    cards = parse_listing(slug, source, page, LISTINGS[slug])
    return [card for card in cards if not (target := urlsplit(card.url)).query
            and re.fullmatch(DETAIL_PATHS[slug], target.path)]


def parse_automotive_detail(slug: str, card: Card, page: str) -> InstitutionArticle:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    title = card.title
    stamp = card.published
    if slug == "anadoluisuzu":
        dates = tree.xpath("//div[@class='newsDetail']//span[@class='date']")
        stamp = published(text(dates[0])) if dates else None
    parts = []
    for node in tree.xpath(BODIES[slug]):
        if slug == "karsan":
            for extra in node.xpath("./h2[contains(@class,'content-title')] | ./div[contains(@class,'news-date')]"):
                if extra.tag == "h2":  # Cards truncate the headline.
                    title = text(extra) or title
                extra.drop_tree()
        if value := body_text(node):
            parts.append(value)
    if not stamp or not parts:
        raise ValueError("Missing automotive article or date")
    image = card.image
    if slug in {"fordotosan", "hyundai"}:
        image = image_url(card.url, tree.xpath("//meta[@property='og:image']/@content")) or image
    if image:
        target = urlsplit(image)
        if target.scheme != "https" or target.netloc not in {urlsplit(card.url).netloc, IMAGE_HOSTS.get(slug)}:
            image = None
    return InstitutionArticle(title=title, publishDate=stamp.date(), content="\n\n".join(dict.fromkeys(parts)),
                              url=card.url, image=image)


DOGUS_FEED = "https://gw.dogusoto.com.tr/gw/News/Search"


def parse_dogus(data: bytes) -> list[Card]:
    # The newsroom's Vue list contains only placeholders. The public endpoint
    # supplies both the article introduction and the rest of the story.
    rows = json.loads(data)["data"]["news"]
    cards = {}
    for row in rows:
        try:
            path = row["permalink"]
            if not row.get("isActive", True) or not re.fullmatch(r"[\w-]+", path):
                continue
            title, stamp = clean(row["name"]), published(row["publishedDate"])
            parts = [body_text(html.fragment_fromstring(row[key], create_parent="div"))
                     for key in ("shortDescription", "description", "description2") if row.get(key)]
            content = "\n\n".join(dict.fromkeys(filter(None, parts)))
            if not title or not stamp or not content:
                continue
            image = row.get("imageUrl") or ""
            image = image_url("https://cdn.dogusoto.com.tr/", [image]) if image.startswith("/Dosyalar/") else None
            url = "https://www.dogusoto.com.tr/" + path
            cards.setdefault(url, Card(url, title, stamp, image, content))
        except (TypeError, KeyError, ValueError, AttributeError, html.etree.ParserError):
            continue
    return sorted(cards.values(), key=lambda card: card.published, reverse=True)
