"""Electricity and natural gas suppliers' newsrooms."""

import json
import re
from html import unescape
from urllib.parse import urljoin, urlsplit

from lxml import html

from app.institutions import Reader
from app.institutions.feeds import download
from app.institutions.parsers import Card, Listing, body_text, clean, image_url, parse_listing, published, text
from app.models import InstitutionArticle


LISTINGS = {
    "enerjisa": Listing("//a[@class='news-card']", ".", ".//p[@class='news-card__date']", ".//h2"),
    "aksa": Listing("//a[@class='primary-card'][starts-with(@href,'/medya-merkezi/bultenler/')]",
                    ".", "", ".//span[@class='pc-primary-title']"),
    "zorlu": Listing("//div[starts-with(@class,'card ')]", ".//a[starts-with(@href,'/basin-bultenleri/')]", "", ".//h5"),
    "igdas": Listing("//tbody/tr", "./th/a[contains(@href,'/kurumsal/haberler-duyurular/')]", "./td[1]"),
}

BODIES = {
    "enerjisa": "//article[@class='news-detail__content']",
    "aksa": "//div[contains(@class,'editor-content')]",
    "zorlu": "//div[contains(@class,'content-parts')]//div[@class='text-start']",
    "aydem": "//div[@class='detailtext']",
    "igdas": "//article//div[@class='rich-text-content']",
    "aksadogalgaz": "//main//article/div[.//p]",
}


def _aydem(source: str, payload: bytes) -> list[Card]:
    cards = {}
    for row in json.loads(payload):
        try:
            path = row["link"].rstrip("/")
            if not re.fullmatch(r"/haber/\d+/[\w%-]+", path) or str(row.get("aktif", 1)) != "1":
                continue
            url = urljoin(source, path + "/")
            title, stamp = clean(unescape(row["baslik"])), published(row["tarih"])
            image = image_url(urljoin(source, "/"), [row.get("resim") or ""])
            if title and stamp:
                cards[url] = Card(url, title, stamp, image)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return sorted(cards.values(), key=lambda card: card.published, reverse=True)


def _press(source: str, page: str) -> list[Card]:
    # Basında Biz includes external publications. Only accept known article routes.
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    cards = {}
    for link in tree.xpath("//main//a[@href][.//h2 and .//p]"):
        try:
            target = urlsplit(urljoin(source, link.get("href")))
            if target.scheme != "https":
                continue
            if target.netloc == urlsplit(source).netloc:
                if not re.fullmatch(r"/tr/kurumsal/(?:basin-bultenleri|basinda-biz)/[\w%-]+/?", target.path):
                    continue
            elif target.netloc != "aposto.com" or not re.fullmatch(r"/s/[a-f0-9]{24}", target.path):
                continue
            url = target._replace(query="", fragment="").geturl()
            title = text(link.xpath(".//h2")[0])
            stamp = published(text(link.xpath(".//p")[0]))
            if title and stamp:
                cards[url] = Card(url, title, stamp, image_url(source, link.xpath(".//img/@src")))
        except ValueError:
            continue
    return sorted(cards.values(), key=lambda card: card.published, reverse=True)


async def list_cards(reader: Reader, source: str) -> list[Card]:
    if reader.slug == "aydem":
        data = await download(urljoin(source, "/functioncustom.php"), reader.settings, "application/json",
                              form={"fonksiyon": "habergetir", "tip": "1", "basla": "0"}, referer=source)
        return await reader._parse(_aydem, source, data)
    page = await reader._html(source)
    if reader.slug == "aksadogalgaz":
        return await reader._parse(_press, source, page)
    return await reader._parse(parse_listing, reader.slug, source, page, LISTINGS[reader.slug])


def _detail(slug: str, card: Card, page: str) -> InstitutionArticle:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    selector = BODIES[slug]
    if slug == "aksadogalgaz" and urlsplit(card.url).netloc == "aposto.com":
        selector = "//h1/following-sibling::div[1][.//p]"
    nodes = tree.xpath(selector)
    if not nodes:
        raise ValueError("Missing energy article")
    stamp = card.published
    images = [card.image or ""]
    if slug == "aksa":
        dates = tree.xpath("//*[contains(@class,'list-item')]/span/text()")
        stamp = published(" ".join(dates))
        images = tree.xpath("//div[contains(@class,'news-detail-page-main')]//img/@src")
    elif slug == "zorlu":
        stamp = published(" ".join(tree.xpath("//p[@class='mt-3']/text()")))
    elif slug == "igdas":
        images = tree.xpath("//article//img/@src")
    parts = []
    for node in nodes:
        for heading in node.xpath("./h1"):
            heading.drop_tree()
        images.extend(node.xpath(".//img/@src"))
        if part := body_text(node):
            parts.append(part)
    content = "\n\n".join(dict.fromkeys(parts))
    image = image_url(card.url, images)
    if not stamp or not (content or (slug == "igdas" and image)):
        raise ValueError("Incomplete energy article")
    return InstitutionArticle(title=card.title, publishDate=stamp.date(), content=content, url=card.url,
                              image=image, contentSource=None if content else "image_only")


async def article(reader: Reader, card: Card) -> InstitutionArticle:
    return await reader._parse(_detail, reader.slug, card, await reader._html(card.url))
