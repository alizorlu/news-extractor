"""Official club listings, article bodies and Eyüpspor's public JSON feed."""

import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit

from lxml import html

from app.institutions.parsers import Card, Listing, body_text, clean, image_url, parse_listing, published, text
from app.models import InstitutionArticle


LISTINGS = {
    "istanbulbasaksehir": Listing("//div[starts-with(@class,'card is-border-rounded')]", ".//h2/a", ".//time"),
    "samsunspor": Listing("//article[@class='news-card']", ".//h2/a", ".//time"),
    "konyaspor": Listing("//article[@class='news-card']", ".//h2/a", ".//span[@class='time']"),
    "goztepespor": Listing("//div[contains(@class,'post-card')]", ".//a[h3]", ".//span[@class='meta-item']", ".//h3"),
    "antalyaspor": Listing("//div[@class='latest-news-grid']/a", ".", ".//*[@class='news-date']", ".//h3"),
    "galatasaray": Listing("//div[@class='other_news_block']", ".//a[@class='title_name']",
                           ".//span[@class='view_more']", summary=".//p[contains(@class,'desc')]"),
    "alanyaspor": Listing("//a[starts-with(@href,'/Haber/')]", ".", ".//time", ".//strong[@class='head2']"),
    "caykurrizespor": Listing("//div[@class='ng-box']", ".//h4/a", ".//ul[@class='post-meta']/li[1]"),
    "gaziantepfutbolkulubu": Listing("//a[@class='newsCuff' or @class='n_item']", ".", "./p/span | .//li", ".//img/@alt"),
    "sivasspor": Listing("//a[@class='manset-buyuk'] | //article[@class='kart']",
                         "self::a | .//h3/a", ".//time", ".//h3"),
    "kocaelispor": Listing("//a[starts-with(@href,'/haber/')]", ".", ".//span[contains(.,'·')]", ".//h3"),
    "genclerbirligi": Listing("//a[@class='kart']", ".", ".//time", ".//h3"),
    # Only the featured Amed card includes a year; use the full date on each detail.
    "amed": Listing("//a[contains(@href,'/news/')][.//h2 or .//h3]", ".", "", ".//h2 | .//h3"),
}

BODIES = {
    "istanbulbasaksehir": "content",
    "samsunspor": "article-body",
    "konyaspor": "article-main",
    "goztepespor": "post-content",
    "antalyaspor": "news-article",
    "galatasaray": "single_all_content",
    "alanyaspor": "detail",
    "caykurrizespor": "post-txt",
    "gaziantepfutbolkulubu": "detail_texts",
    "sivasspor": "yazi-govde",
    "kocaelispor": "prose-club",
    "genclerbirligi": "metin-govde",
    "amed": "prose",
}

# Match article routes, not pagination, category menus or unrelated external links.
ARTICLE_PATHS = {
    "fenerbahce": r"/haberler/[^/]+/\d{4}/\d{1,2}/[^/]+",
    "besiktas": r"/tr/haber/\d+/[^/]+",
    "trabzonspor": r"/tr/haberler/[^/]+",
}


def _link_cards(slug: str, source: str, page: str) -> list[Card]:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    cards = {}
    host = urlsplit(source).netloc.removeprefix("www.")
    for link in tree.xpath("//a[@href]"):
        try:
            target = urlsplit(urljoin(source, link.get("href")))
        except ValueError:
            continue
        if target.scheme != "https" or target.netloc.removeprefix("www.") != host:
            continue
        if not re.fullmatch(ARTICLE_PATHS[slug], target.path.rstrip("/"), re.I):
            continue
        url = target._replace(fragment="", query="").geturl()
        headings = link.xpath(".//h3 | .//h2 | .//h4")
        title = link.get("title") or (text(headings[-1]) if headings else text(link))
        image = image_url(source, link.xpath(".//img/@data-src | .//img/@src"))
        existing = cards.get(url)
        if not existing or not existing.title:
            cards[url] = Card(url, title, None, image or (existing.image if existing else None))
    return list(cards.values())


def parse_club_listing(slug: str, source: str, page: str) -> list[Card]:
    if slug in ARTICLE_PATHS:
        return _link_cards(slug, source, page)
    return parse_listing(slug, source, page, LISTINGS[slug])


def _detail_date(tree) -> datetime | None:
    values = tree.xpath("//meta[@property='article:published_time']/@content | //time/@datetime")
    values += [text(node) for node in tree.xpath("//time | //span | //small | //*[contains(@class,'date')]")
               if len(node.text_content()) < 80]
    for value in values:
        try:
            if stamp := published(value):
                return stamp
        except ValueError:
            continue
    return None


def parse_club_detail(slug: str, card: Card, page: str) -> InstitutionArticle:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    stamp = card.published or _detail_date(tree)
    title = card.title
    images = tree.xpath("//meta[@property='og:image']/@content")
    if slug in ARTICLE_PATHS:
        from trafilatura import bare_extraction

        article = bare_extraction(page, url=card.url, with_metadata=True, include_comments=False)
        if not article:
            raise ValueError("No article")
        title = article.title or title
        content = (article.text or "").strip()
        stamp = stamp or published(article.date or "")
    else:
        nodes = tree.find_class(BODIES[slug])
        if not nodes:
            if slug == "galatasaray" and card.summary and stamp and tree.xpath("//*[@id='error_box_2']"):
                return InstitutionArticle(title=title, publishDate=stamp.date(), url=card.url,
                                          image=card.image, content=card.summary, contentSource="listing_summary")
            raise ValueError("Missing club article")
        body = nodes[0]
        for node in body.xpath(
            "./h1 | ./div[@class='meta' or @class='is-size-7' or @class='news-categories'] | "
            ".//*[@class='post-meta' or @class='ig-gomme' or @class='photo-gallery-title' or "
            "@class='news-gallery-three' or @class='detail_share' or contains(@class,'social_share')]"
        ):
            node.drop_tree()
        if slug == "caykurrizespor":
            for heading in body.xpath("./h3"):
                heading.drop_tree()
        if slug == "galatasaray" and tree.find_class("single_title"):
            title = text(tree.find_class("single_title")[0])
        content = body_text(body)
        images += body.xpath(".//img/@data-src | .//img/@src")
        if slug == "antalyaspor" and not content and card.image and stamp:
            return InstitutionArticle(title=title, publishDate=stamp.date(), url=card.url,
                                      image=card.image, content="", contentSource="image_only")
    if not title or not content or not stamp:
        raise ValueError("Incomplete club article")
    # These pages publish a generic logo or a malformed social image in og:image.
    if slug in {"amed", "caykurrizespor", "antalyaspor"} and card.image:
        images = [card.image]
    return InstitutionArticle(title=title, publishDate=stamp.date(), content=content, url=card.url,
                              image=image_url(card.url, images) or card.image)


def parse_eyupspor(source: str, payload: bytes) -> list[Card]:
    rows = json.loads(payload)["data"]
    cards = {}
    for row in rows:
        try:
            if not re.fullmatch(r"[\w-]+", row["slug"]):
                continue
            url = f"{source}/{row['slug']}"
            stamp = datetime.fromisoformat(row["published_at"])
            if stamp.tzinfo:
                stamp = stamp.astimezone(timezone(timedelta(hours=3))).replace(tzinfo=None)
            title = clean(row["title"])
            content = body_text(html.fragment_fromstring(row["body_content"], create_parent="div"))
            image = image_url(source, [row.get("cover_image_url") or ""])
            if title and content:
                cards[url] = Card(url, title, stamp, image, content)
        except (ValueError, KeyError, TypeError, AttributeError, html.etree.ParserError):
            continue
    return sorted(cards.values(), key=lambda card: card.published, reverse=True)
