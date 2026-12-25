"""Institution-specific HTML templates. Only follow same-origin detail links."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urljoin, urlsplit

from lxml import html

from app.models import InstitutionArticle
from app.site_rules import MONTHS


@dataclass(frozen=True)
class Card:
    url: str
    title: str
    published: datetime | None
    image: str | None = None
    content: str | None = None
    summary: str | None = None


@dataclass(frozen=True)
class Listing:
    rows: str
    link: str
    date: str
    title: str = "."
    summary: str = ""


LISTINGS = {
    "iletisimbaskanligi": Listing("//article", ".//h2/a", ".//*[@class='entry__meta-date']"),
    "cumhurbaskanligi": Listing("//*[@id='divContentList']//dl", ".//dd/a", ".//dt"),
    "tbmm": Listing("//a[starts-with(@href,'/Haber/')]", ".", ".//*[@class='art']", ".//*[@class='arb']"),
    "afad": Listing("//a[contains(@class,'news-card-horizontal')]", ".", ".//*[@class='cardDate']", ".//h5"),
    "btk": Listing("//a[starts-with(@href,'/haberler/')][.//h3]", ".", ".//span[last()]", ".//h3"),
    "rekabet": Listing("//table[contains(@class,'yantablo1')]", ".//a", ".//tr[1]/td[2]", ".//td[@class='tablotitle']"),
    "epdk": Listing("//div[contains(@class,'kategori-satir')]", ".//h2/a", ".//*[contains(@class,'pop-tarih')]"),
    "rtuk": Listing("//h3[@class='list-heading']/ancestor::li[1]", ".//h3[@class='list-heading']/a", ".//time"),
    "kvkk": Listing("//div[@class='news__box']", ".//div[@class='news__box-meta']/a", ".//p[@class='date']"),
    "anasayasa": Listing("//a[contains(@href,'/tr/haberler/')][.//h6]", ".", ".//p[@class='date']", ".//h6"),
    "yargitay": Listing("//article", ".//a[@class='category-full-title-link']", ".//*[@class='article-date-badge']"),
    "sayistay": Listing("//h4", "./a[starts-with(@href,'/duyuru/')]", "./strong"),
    # YÖK only gives day and month on its cards. The detail page carries the year.
    "yok": Listing("//div[contains(@class,'blog-post-item')]", ".//h3[@class='title']/a", ""),
    "osym": Listing("//a[@class='duyuru-list-item']", ".", ".//div[1]", ".//*[@class='duyuru-list-title']"),
    "tubitak": Listing("//div[@class='views-row']", ".//div[contains(@class,'views-field-title')]//a", ".//time"),
}

# Prefer the narrowest body. Multiple matching paragraphs/sections belong to the same story.
BODIES = {
    "iletisimbaskanligi": ("#content_original_tr_TR", "entry__article"),
    "cumhurbaskanligi": ("#divContentArea",),
    "tbmm": ("#haber-detay-ozet", "#haber-detay-aciklama"),
    "afad": ("icerik",),
    "btk": ("prose",),
    "rekabet": ("yazi01",),
    "epdk": ("blok-icerik",),
    "rtuk": ("#content",),
    "kvkk": ("news__detail-article",),
    "anasayasa": ("sayfaicerigi", "content-text"),
    "yargitay": ("article-text",),
    "sayistay": ("etkinlikVeDuyuru",),
    "yok": ("post-content",),
    "osym": ("icerikDiv",),
    "tubitak": ("field--name-field-icerik",),
    "who": ("sf-detail-body-wrapper",),
}


def clean(value: str) -> str:
    return " ".join(value.replace("\u200b", "").split())


def text(node) -> str:
    return clean(" ".join(node.itertext()))


def published(value: str) -> datetime | None:
    value = clean(value)
    if match := re.search(r"\b(\d{4}-\d\d-\d\d)(?:[T ](?:- )?(\d\d:\d\d))?", value):
        return datetime.fromisoformat(match[1] + "T" + (match[2] or "00:00"))
    match = re.search(r"\b(\d{1,2})[./ ]+(\w+),?[./ ]+(\d{4})\b", value)
    if not match:
        return None
    day, month, year = match.groups()
    name = month.replace("İ", "i").replace("I", "ı").lower()
    if len(name) == 3 and not name.isdigit():
        name = next((item for item in MONTHS if item.startswith(name)), name)
    if name in MONTHS:
        month = MONTHS.index(name) + 1
    elif not month.isdigit():
        return datetime.strptime(match[0], "%d %B %Y")
    return datetime(int(year), int(month), int(day))


def image_url(base: str, candidates: list[str]) -> str | None:
    for value in candidates:
        if not value.strip() or value.startswith("data:") or re.search(r"default-image|/logos/|/icons/", value):
            continue
        try:
            url = urljoin(base, value.strip())
            if urlsplit(url).scheme in {"http", "https"}:
                return url
        except ValueError:
            continue
    return None


def parse_listing(
    slug: str, source: str, page: str, rule: Listing | None = None,
    parse_date: Callable[[str], datetime | None] = published,
) -> list[Card]:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    rule = rule or LISTINGS[slug]
    cards = {}
    for row in tree.xpath(rule.rows):
        try:
            link = row.xpath(rule.link)[0]
            href = link.get("href", "").strip()
            if not href or href.startswith("#"):
                continue
            target = urlsplit(urljoin(source, href))
            if target.scheme != "https" or target.netloc != urlsplit(source).netloc:
                continue
            if slug == "iletisimbaskanligi" and not re.fullmatch(r"/turkce/haberler/detay/[\w-]+/?", target.path):
                continue
            url = target._replace(fragment="").geturl()
            heading = link if rule.title == "." else row.xpath(rule.title)[0]
            title = clean(heading) if isinstance(heading, str) else text(heading)
            if not title or url in cards or url == source:
                continue
            stamp = None
            if rule.date:
                node = row.xpath(rule.date)[0]
                stamp = parse_date(node.get("datetime") or text(node))
                if not stamp:
                    continue
            images = row.xpath(".//@data-resim-yolu | .//img/@data-src | .//div[@class='img lazy']/@data-src"
                               " | .//div[contains(@class,'mkeHaberImg')]/@data-src")
            images = images or row.xpath(".//img/@src")
            if slug == "epdk":
                for style in row.xpath(".//@style"):
                    images.extend(re.findall(r"""background-image:\s*url\(['"]?([^'")]+)""", style))
            summaries = row.xpath(rule.summary) if rule.summary else []
            cards[url] = Card(url, title, stamp, image_url(source, images),
                              summary=text(summaries[0]) if summaries else None)
        except (IndexError, ValueError):
            continue
    return sorted(cards.values(), key=lambda c: c.published or datetime.min, reverse=True)


def body_text(body) -> str:
    for node in body.xpath(
        ".//aside | .//script | .//style | .//noscript | .//form | .//button | .//iframe | "
        ".//*[@hidden] | .//*[@class='news__detail-article-title'] | .//h2[@class='title'] | "
        ".//*[@class='news__detail-photos'] | .//*[@class='pop-tarih']"
    ):
        node.drop_tree()
    for node in body.iter("p", "br", "li", "h2", "h3", "h4", "div", "tr", "blockquote"):
        node.tail = "\n" + (node.tail or "")
    return "\n\n".join(line for part in body.text_content().splitlines() if (line := clean(part)))


def parse_detail(slug: str, card: Card, page: str) -> InstitutionArticle:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    stamp = card.published
    title = card.title
    if slug == "yok":
        meta = tree.find_class("blog-item-meta")
        stamp = published(text(meta[0])) if meta else None
    elif slug == "rtuk":
        headings = tree.xpath("//article//h5")
        if headings and text(headings[0]):
            title = text(headings[0])
    if not stamp:
        raise ValueError("Missing publication date")
    images = tree.xpath("//meta[@property='og:image']/@content")
    if slug == "tubitak":
        images += tree.xpath("//article//img[@class='image-style-original']/@src")
    if slug == "sayistay":
        images += tree.xpath("//article//img/@src")
    parts = []
    for selector in BODIES[slug]:
        if selector.startswith("#"):
            nodes = tree.xpath("//*[@id=$name]", name=selector[1:])
        else:
            nodes = tree.find_class(selector)
        for node in nodes:
            content = body_text(node)
            images += node.xpath(".//img/@src")
            if content:
                parts.append(content)
        if parts and slug != "tbmm":
            break
    if not parts:
        raise ValueError("Missing article body")
    return InstitutionArticle(
        title=title, publishDate=stamp.date(), url=card.url, content="\n\n".join(dict.fromkeys(parts)),
        image=image_url(card.url, images) or card.image,
    )
