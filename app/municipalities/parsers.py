"""Official municipal archive templates and İstanbul's public Strapi feed."""

import json
import re
from datetime import datetime, timedelta, timezone
from html import unescape
from urllib.parse import urlsplit

from lxml import html

from app.institutions.parsers import Card, Listing, body_text, clean, image_url, parse_listing, published, text
from app.models import InstitutionArticle


LISTINGS = {
    "ankarabb": Listing("//a[@class='news-item' or contains(@class,'announcement-list-item')]", ".",
                        ".//span[1]", ".//strong | .//span[@class='title']"),
    "izmirbb": Listing("//div[@class='haberler-tab-box']", ".//a[@class='haber-tabs-detay-git']",
                       ".//span", ".//h3"),
    "bursabb": Listing("//a[contains(@class,'arsiv-kart')]", ".", ".//span[@class='arsiv-tarih']", ".//h2"),
    "konyabb": Listing("//article/a[contains(@class,'news-inner')]", ".", ".//div[@class='news-date']",
                       ".//img/@alt"),
    # Exclude the separate "En Çok Okunan Haberler" section.
    "adanabb": Listing("//div[contains(@class,'act-side')]//div[@class='card']", ".//h6/a",
                       ".//div[@class='item-time']"),
    "sanliurfabb": Listing("//div[@class='cell-sm-4']/a[contains(@href,'/icerik/')]", ".", "", ".//h5"),
    "gaziantepbb": Listing("//a[contains(@href,'/tr/haberler/')][.//h2]", ".",
                           ".//span[contains(@class,'badge') and contains(.,'.')]", ".//h2"),
    # Kocaeli places the latest news in the slider before the regular cards.
    "kocaelibb": Listing("//a[@class='title' or @class='card'][contains(@href,'/haber/')]", ".", "",
                         "./text()[normalize-space()] | .//h4"),
}
GAZIANTEP_NOTICES = Listing("//tbody/tr", ".//a[contains(@href,'/tr/basin/duyurular/')]", "./td[2]", "./td[1]")

BODIES = {
    "ankarabb": "//div[@class='news-body']",
    "izmirbb": "//div[@class='izbel-description-content']/span[@class='italic-span']/following-sibling::div[1]",
    "bursabb": "//*[@id='icerik']",
    "konyabb": "//div[contains(@class,'post-single-body')]",
    "adanabb": "//div[contains(@class,'news-box')]/div[@class='card-body']",
    "sanliurfabb": "//div[@class='icerikler']/div[contains(@class,'section-top-15')]",
    "gaziantepbb": "//div[contains(@class,'ck-content')]",
    "kocaelibb": "//div[@class='content_text']",
}


def parse_ibb_feed(source: str, payload: bytes) -> list[Card]:
    rows = json.loads(payload)["data"]
    cards = {}
    for row in rows:
        try:
            item = row["attributes"]
            identifier = str(row["id"])
            if not re.fullmatch(r"[0-9]+", identifier):
                continue
            # The website's client-side slug routes can return 404 on direct access.
            url = source.split("?", 1)[0] + "/" + identifier
            stamp = datetime.fromisoformat(item["publishedAt"])
            if stamp.tzinfo:
                stamp = stamp.astimezone(timezone(timedelta(hours=3))).replace(tzinfo=None)
            title = clean(unescape(item["title"]))
            # İBB often publishes the complete announcement in excerpt alone.
            value = item.get("content") or item.get("excerpt") or ""
            content = body_text(html.fragment_fromstring(value, create_parent="div"))
            media = (item.get("featuredMedia") or {}).get("data") or {}
            image = image_url(source, [media.get("attributes", {}).get("url") or ""])
            if title and content:
                cards.setdefault(url, Card(url, title, stamp, image, content))
        except (KeyError, ValueError, TypeError, AttributeError, OverflowError, html.etree.ParserError):
            continue
    return sorted(cards.values(), key=lambda card: card.published, reverse=True)


def _listing_date(value: str) -> datetime | None:
    # Adana includes an abbreviated weekday between month and year.
    value = re.sub(r"^(\d{1,2} \w+) \w{3} (\d{4})$", r"\1 \2", value)
    if re.fullmatch(r"\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}", value):
        return datetime.strptime(value, "%d.%m.%Y %H:%M")
    return published(value)


def parse_municipality_listing(slug: str, source: str, page: str) -> list[Card]:
    rule = LISTINGS[slug]
    if slug == "gaziantepbb" and source.endswith("/duyurular"):
        rule = GAZIANTEP_NOTICES
    return parse_listing(slug, source, page, rule, parse_date=_listing_date)


def parse_municipality_detail(slug: str, card: Card, page: str) -> InstitutionArticle:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    nodes = tree.xpath(BODIES[slug])
    if not nodes:
        raise ValueError("Missing municipality article body")
    body = nodes[0]
    stamp = card.published
    if slug == "sanliurfabb":
        dates = body.xpath("./div[starts-with(normalize-space(.),'Eklenme Tarihi:')]")
        stamp = published(text(dates[0])) if dates else None
        for node in body.xpath("./div[contains(text(),'Tarihi:') or contains(@class,'addthis_toolbox')]"):
            node.drop_tree()
    elif slug == "kocaelibb":
        dates = tree.xpath("//span[contains(text(),'Bu içerik')]/strong")
        stamp = datetime.strptime(text(dates[0]), "%d-%m-%Y %H:%M") if dates else None
    elif slug == "adanabb":
        for node in body.find_class("item-time"):
            node.drop_tree()

    # Konya renders the lead and the full story in separate sibling blocks.
    parts = [body_text(node) for node in nodes] if slug == "konyabb" else [body_text(body)]
    if slug == "gaziantepbb" and "/basin/duyurular/" in urlsplit(card.url).path:
        # Some announcements consist only of a table of documents and validity dates.
        for row in body.xpath("../div/table/tbody/tr[th]"):
            parts.append(" — ".join(text(cell) for cell in row.xpath("./th | ./td[position() <= 2]")))

    content = "\n\n".join(filter(None, parts))
    if not stamp or not content:
        raise ValueError("Incomplete municipality article")
    images = []
    if slug != "ankarabb":  # Ankara's og:image is a site-wide placeholder.
        images += tree.xpath("//meta[@property='og:image']/@content")
    images += [card.image or "", *body.xpath(".//img/@src")]
    placeholders = ("/varsayilan-gorsel.jpg", "/assets/logo.png", "/cover_img_default.jpg")
    image = image_url(card.url, [url for url in images if not url.endswith(placeholders)])
    return InstitutionArticle(title=card.title, publishDate=stamp.date(), content=content,
                              url=card.url, image=image)
