"""Defense industry news lists, article bodies and ASFAT's public archive."""

import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit

from lxml import html

from app.institutions.parsers import Card, Listing, body_text, clean, image_url, parse_listing, published, text
from app.models import InstitutionArticle


DATED_LINK = Listing("//a[.//span[@class='item_title']]", ".", ".//span[@class='item_date']",
                     ".//span[@class='item_title']")
LISTINGS = {
    "havelsan": DATED_LINK,
    "stm": DATED_LINK,
    "fnss": DATED_LINK,
    "nurol": DATED_LINK,
    "mke": Listing("//a[starts-with(@href,'/Haberler/')][.//time]", ".", ".//time", ".//p[contains(@class,'entry-title')]"),
    "otokar": Listing("//a[contains(@class,'article-card')]", ".", ".//span[@class='card-date']", ".//h2"),
    "bmc": Listing("//a[@class='box'][contains(@href,'haberler/')]", ".", ".//div[@class='description']/span",
                   ".//div[@class='description']/p"),
    "tei": Listing("//li[.//span[@class='item-date']]", ".//a[contains(@href,'/basin-bultenleri/')]",
                   ".//span[@class='item-date']", ".//span[@class='item-title']"),
    "alp": Listing("//a[@class='list-quotes']", ".", ".//span[@class='cat-name']", ".//h1"),
    "tubitaksage": Listing("//div[@data-elementor-type='loop-item']", ".//h2/a[contains(.,'Devam')]",
                           ".//time", ".//h1"),
    "sarsilmaz": Listing("//li[contains(@class,'grid-item')]", ".//a[contains(@class,'card-title')]",
                         ".//a[contains(@class,'categories-btn')]"),
    "tisarms": Listing("//div[a[starts-with(@href,'/haberler/')]]", "./a[starts-with(@href,'/haberler/')]",
                       "./span[2]/p", "./span[1]"),
    "aspilsan": Listing("//article[.//time]", ".//a[@class='w-grid-item-anchor']", ".//time", ".//h2"),
    # Baykar's lead story has its date outside the link, unlike the grid below it.
    "baykar": Listing("//section[.//time and not(.//a//time)] | //a[starts-with(@href,'/tr/haberler/')][.//time]",
                      "self::a | .//a[starts-with(@href,'/tr/haberler/')][.//h2]", ".//time", ".//h2"),
}

_COLUMNS = "//div[starts-with(@id,'column_')][.//p][not(ancestor::footer or ancestor::header)]"
BODIES = {
    "havelsan": _COLUMNS,
    "fnss": _COLUMNS,
    "nurol": _COLUMNS,
    "stm": _COLUMNS,
    "tei": _COLUMNS,
    "mke": "//*[@id='tabHaber']//div[@class='item-content']",
    "otokar": "//article[contains(@class,'primary-article')]//div[contains(@class,'section-desc')]",
    "bmc": "//main//div[@class='description'][.//p]",
    "alp": "//section[contains(@class,'back-white')]//div[h2 and p]",
    "tubitaksage": "//div[contains(@class,'elementor-widget-theme-post-content')]",
    "sarsilmaz": "//section//div[contains(@class,'last-paragraph')][.//p]",
    "tisarms": "//section//span[p]",
    "aspilsan": "//div[contains(@class,'post_content')]",
    "baykar": "//main//div[contains(@class,'type-lead')][.//p]",
}


def _us_date(value: str) -> datetime:
    return datetime.strptime(value, "%m/%d/%Y")


def parse_defense_listing(slug: str, source: str, page: str) -> list[Card]:
    # BMC's relative links refer to the site root.
    base = urljoin(source, "/") if slug == "bmc" else source
    cards = parse_listing(slug, base, page, LISTINGS[slug], _us_date if slug == "alp" else published)
    if slug == "mke":
        # The archive contains mistyped future years (e.g. 2056).
        today = datetime.now(timezone(timedelta(hours=3))).date()
        cards = [card for card in cards if card.published and card.published.date() <= today]
    return cards


def parse_defense_detail(slug: str, card: Card, page: str) -> InstitutionArticle:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    nodes = tree.xpath(BODIES[slug])
    if not nodes or not card.published:
        raise ValueError("Missing defense article")
    if slug == "alp":
        nodes = [node for node in nodes if text(node.find("h2")) == card.title]
        if not nodes:
            raise ValueError("Alp article title differs from listing")
        for node in nodes:
            node.find("h2").drop_tree()
    parts = []
    for node in nodes:
        for extra in node.xpath("./header | ./h1 | .//nav | .//footer"):
            extra.drop_tree()
        value = body_text(node)
        if value and value != card.title:
            parts.append(value)
    content = "\n\n".join(dict.fromkeys(parts))
    if not content:
        raise ValueError("Empty defense article")
    images = tree.xpath("//meta[@property='og:image']/@content")
    if slug in {"baykar", "sarsilmaz"}:
        # The social preview is the same for all articles on these sites.
        images = tree.xpath("//img[@alt=$title]/@src", title=card.title)
    images += [card.image or "", *nodes[0].xpath(".//img/@data-src | .//img/@src")]
    image = image_url(card.url, [url for url in images if not re.search(r"/(?:loader|logo)[.-]", url, re.I)])
    return InstitutionArticle(title=card.title, publishDate=card.published.date(), content=content,
                              url=card.url, image=image)


ASFAT_FEED = "https://asfat.com.tr/news/datas?pageNumber=1"


@dataclass(frozen=True)
class AsfatCard(Card):
    body_url: str | None = None


def parse_asfat(payload: bytes) -> list[AsfatCard]:
    cards = {}
    for row in json.loads(payload)["result"]:
        try:
            code, slug = row["guidCode"], row["permaLink"]
            if not row.get("isActive", True) or not re.fullmatch(r"[\w-]+", code) or not re.fullmatch(r"[\w-]+", slug):
                continue
            title, stamp = clean(row["title"]), published(row["publishDate"])
            if not title or not stamp:
                continue
            url = f"https://asfat.com.tr/haberler/{code}/{slug}"
            target = urlsplit(row.get("content") or "")
            valid = (target.scheme == "https" and target.netloc == "cdn.asfat.com.tr"
                     and re.fullmatch(r"/newsContent/\d+/[\w-]+\.html", target.path))
            cards[url] = AsfatCard(url, title, stamp, image_url(url, [row.get("coverImage") or ""]),
                                   summary=clean(row.get("summary") or ""), body_url=target.geturl() if valid else None)
        except (TypeError, KeyError, ValueError, AttributeError):
            continue
    return sorted(cards.values(), key=lambda card: card.published, reverse=True)


def asfat_detail(card: AsfatCard, data: bytes) -> InstitutionArticle:
    body = body_text(html.fragment_fromstring(data.decode("utf-8"), create_parent="div")) if data else ""
    summary = card.summary or ""
    content = body if body.startswith(summary) else "\n\n".join(filter(None, [summary, body]))
    if not content or not card.published:
        raise ValueError("Missing ASFAT content")
    return InstitutionArticle(title=card.title, publishDate=card.published.date(), content=content,
                              url=card.url, image=card.image, contentSource=None if body else "listing_summary")
