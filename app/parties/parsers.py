"""Political party listing and article templates."""

import re
from dataclasses import replace
from datetime import datetime
from urllib.parse import urljoin, urlsplit

from lxml import html

from app.institutions.parsers import Card, Listing, body_text, image_url, parse_listing, published, text
from app.models import InstitutionArticle


LISTINGS = {
    "chp": Listing("//a[contains(@class,'journal-allnews-news-border')]", ".", ".//p[contains(@class,'date')]", ".//h4"),
    "demparti": Listing("//div[@class='box']", ".//div[@class='box-content-header']/a", ""),
    "mhp": Listing("//a[@class='mhp_table_link'][contains(@href,'/konusma/')]", ".", "."),
    "yenidenrefahpartisi": Listing("//div[contains(@class,'news animate-box')]", ".//a[@class='devam']", "",
                                    ".//div[@class='title']"),
    "zaferpartisi": Listing("//a[starts-with(@href,'/haberler/')][.//h3]", ".", ".//p[1]", ".//h3"),
    "tip": Listing("//a[starts-with(@class,'parti-card ')]", ".", ".//span[contains(@class,'date-pill')]", ".//h3"),
    "bbp": Listing("//a[contains(@href,'/haber/')][.//h3]", ".", ".//span[@class='card-date']", ".//h3"),
    "dp": Listing("//div[@class='inside-box']", ".//div[@class='in']/a", ""),
    "dsp": Listing("//div[@class='news-single-items-two']", ".//h4/a", ".//div[@class='post-date']"),
    "emekpartisi": Listing("//article[contains(@class,'cmsms_archive_type')]", ".//h3/a", ""),
    "tkp": Listing("//div[contains(@class,'jnews_category_content_wrapper')]//article", ".//h3/a",
                   ".//div[@class='jeg_meta_date']"),
}

BODIES = {
    "chp": "sub-news-detail-content",
    "demparti": "page-content",
    "mhp": "ana_icerik",
    "yenidenrefahpartisi": "detay_kutu",
    "zaferpartisi": "article-body",
    "tip": "post-content",
    "bbp": "details",
    "dp": "haber-d",
    "dsp": "blog-list-items",
    "emekpartisi": "cmsms_post_content",
    "tkp": "content-inner",
}

# Limit the general article extractor to the party's own detail paths.
DETAIL_PATHS = {
    "akparti": r"/haberler/[\w%-]+",
    "devapartisi": r"/parti/e-arsiv/[\w%-]+",
    "hudapar": r"/haberler/[\w%-]+",
    "iyiparti": r"/[\w%]+-[\w%-]+",
}


def _links(slug: str, source: str, page: str) -> list[Card]:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    cards = {}
    for link in tree.xpath("//a[@href][not(ancestor::nav or ancestor::footer)]"):
        try:
            target = urlsplit(urljoin(source, link.get("href")))
        except ValueError:
            continue
        if target.scheme != "https" or target.netloc != urlsplit(source).netloc:
            continue
        if not re.fullmatch(DETAIL_PATHS[slug], target.path.rstrip("/")):
            continue
        if slug == "iyiparti" and not link.xpath("ancestor::h3 | .//h3 | ancestor::article"):
            continue
        url = target._replace(query="", fragment="").geturl()
        heading = link.xpath(".//h2 | .//h3 | .//h4")
        title = text(heading[0]) if heading else link.get("title") or text(link)
        image = image_url(source, link.xpath(".//img/@data-src | .//img/@src"))
        date = re.search(r"-(\d\d-\d\d-\d{4})-\d\d-\d\d-\d\d/?$", target.path)
        try:
            stamp = published(date[1].replace("-", ".")) if date else None
        except ValueError:
            continue
        old = cards.get(url)
        if not old or not old.title:
            cards[url] = Card(url, title, stamp, image or (old.image if old else None))
    return sorted(cards.values(), key=lambda card: card.published or datetime.min, reverse=True)


def _announcements(source: str, page: str) -> list[Card]:
    # BBP publishes each announcement in full on the list, with no detail link.
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    cards = []
    for node in tree.find_class("anc"):
        try:
            stamp = published(text(node.find_class("date")[0]))
            title = text(node.find_class("title")[0])
            content = body_text(node.find_class("content")[0])
            image = image_url(source, node.getparent().xpath("./img/@src"))
            if title and stamp and content:
                cards.append(Card(source, title, stamp, image, content))
        except (IndexError, ValueError):
            continue
    return sorted(cards, key=lambda card: card.published, reverse=True)


def parse_party_listing(slug: str, source: str, page: str) -> list[Card]:
    if slug in DETAIL_PATHS:
        return _links(slug, source, page)
    if slug == "bbp" and source.endswith("/duyurular"):
        return _announcements(source, page)
    # These two sites use <base href="/"> for relative detail links.
    base = urljoin(source, "/") if slug in {"mhp", "yenidenrefahpartisi"} else source
    cards = parse_listing(slug, base, page, LISTINGS[slug])
    if slug == "mhp":
        return [replace(c, title=re.sub(r"^\d{2}\.\d{2}\.\d{4}\s*-\s*", "", c.title)) for c in cards]
    if slug == "demparti":
        return [replace(c, url=c.url.rstrip("/") + "/") for c in cards]
    if slug == "tkp":
        # The news archive also embeds statements and other sections.
        return [c for c in cards if c.url.startswith(source) and c.url != source]
    return cards


def _detail_date(slug: str, tree) -> datetime | None:
    if slug == "demparti":
        # The publication date is the signature at the end, not dates mentioned in the speech.
        nodes = tree.find_class("page-content")
        value = text(nodes[0]) if nodes else ""
        match = re.search(r"(\d{1,2}[ ./]+\w+[ ./]+\d{4})\s*$", value)
        if match:
            return published(match[1])
    values = tree.xpath("//meta[@property='article:published_time']/@content | //time/@datetime")
    values += [text(n) for cls in ("tarih", "date", "cmsms_post_date") for n in tree.find_class(cls)]
    for value in values:
        try:
            if stamp := published(value):
                return stamp
        except ValueError:
            continue
    return None


def parse_party_detail(slug: str, card: Card, page: str) -> InstitutionArticle:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    title = card.title
    stamp = card.published or _detail_date(slug, tree)
    images = tree.xpath("//meta[@property='og:image']/@content")
    if slug in DETAIL_PATHS:
        from trafilatura import bare_extraction

        article = bare_extraction(page, url=card.url, with_metadata=True, include_comments=False)
        if not article:
            raise ValueError("No article found")
        title = article.title or title
        stamp = stamp or published(article.date or "")
        content = (article.text or "").strip()
    else:
        parts = []
        # CHP repeats the same class on the outer article and each nested block.
        nodes = tree.xpath(
            "//*[contains(concat(' ',normalize-space(@class),' '),$cls)]"
            "[not(ancestor::*[contains(concat(' ',normalize-space(@class),' '),$cls)])]",
            cls=f" {BODIES[slug]} ",
        )
        for node in nodes:
            if slug == "dp" and (headings := node.xpath("./h1")):
                title = text(headings[0]) or title
            for extra in node.xpath(
                ".//*[@class='icerik_altmenu' or @class='baslikbasinmetin' or @class='addtoany_header']"
                " | ./h1 | ./div[@class='tarih' or contains(concat(' ',@class,' '),' date ')]"
            ):
                extra.drop_tree()
            images += node.xpath(".//img/@src")
            if value := body_text(node):
                parts.append(value)
        content = "\n\n".join(dict.fromkeys(parts))
    if not title or not stamp or not content:
        raise ValueError("Incomplete party article")
    return InstitutionArticle(title=title, publishDate=stamp.date(), url=card.url, content=content,
                              image=card.image or image_url(card.url, images))
