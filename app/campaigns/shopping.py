"""A101 Kapıda, Ekstra and Pati campaigns."""

import json
import re
from dataclasses import replace
from datetime import date
from urllib.parse import urljoin, urlsplit

from lxml import html

from app.banks.campaigns import CampaignReader, Offer, period
from app.institutions.catalog import Institution
from app.institutions.parsers import clean, image_url, published, text
from app.models import Campaign


SHOPPING = {
    "a101": Institution("A101", 3, (
        "https://www.a101.com.tr/kapida/kampanyalar",
        "https://www.a101.com.tr/kampanyalar",
        "https://www.a101.com.tr/pati/kampanyalar",
    ), total=3),
}

_DETAIL = re.compile(r"/(?:(?:kapida|pati|ekstra)/)?kampanya/[\w-]+/?")
_UNTIL = re.compile(
    r"\b(\d{1,2}(?:[./]\d{1,2}[./]| [a-zçğıöşü]+ )\d{4})"
    r"(?: saat \d{1,2}[:.]\d{2})?(?:['’][ae])?(?: tarihine)? kadar\b", re.I,
)


def _stamp(value):
    if isinstance(value, str):
        try:
            stamp = published(value)
            return stamp.date() if stamp else None
        except ValueError:
            pass
    return None


def _embedded(tree, source):
    """Read campaign records on pages where JavaScript owns the card links."""
    for script in tree.xpath("//script[@id='__NEXT_DATA__']/text()"):
        try:
            stack = [json.loads(script)]
        except (ValueError, RecursionError):
            continue
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(reversed(node))
            elif isinstance(node, dict):
                for key, value in node.items():
                    if isinstance(value, list) and key.lower() in {"campaigns", "campaignlist", "kampanyalar"}:
                        for row in value:
                            if not isinstance(row, dict):
                                continue
                            link = row.get("url") or row.get("href")
                            if not link and isinstance(row.get("slug"), str):
                                link = source.removesuffix("kampanyalar") + "kampanya/" + row["slug"]
                            yield (link, row.get("title") or row.get("name"), row.get("imageUrl") or row.get("image"),
                                   _stamp(row.get("startDate")), _stamp(row.get("endDate")))
                    elif isinstance(value, (dict, list)):
                        stack.append(value)


def _cards(tree, source):
    yield from _embedded(tree, source)
    for link in tree.xpath("//a[contains(@href,'kampanya/')] | //*[@data-href and .//h3]"):
        headings = link.xpath(".//h3 | .//h2")
        title = text(headings[0]) if headings else link.get("title") or text(link)
        image = link.xpath("string(.//img/@data-src)") or link.xpath("string(.//img/@src)")
        start, end = period(text(link), None)
        yield link.get("href") or link.get("data-href"), title, image, start, end


def a101_listing(source: str, page: str) -> list[Offer]:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    offers = {}
    for link, title, image, start, end in _cards(tree, source):
        if not isinstance(link, str) or not isinstance(title, str):
            continue
        try:
            target = urlsplit(urljoin(source, link))
        except ValueError:
            continue
        if target.scheme != "https" or target.netloc != "www.a101.com.tr" or not _DETAIL.fullmatch(target.path):
            continue
        title = clean(title)
        if not title or title.casefold().startswith("ötv bilgilendirme"):
            continue
        url = target._replace(query="", fragment="", path=target.path.rstrip("/")).geturl()
        cover = image_url(source, [image]) if isinstance(image, str) else None
        if url in offers:
            if cover and not offers[url].image:
                offers[url] = replace(offers[url], image=cover)
            continue
        offers[url] = Offer(url, title, cover, start, end)
    return sorted(offers.values(), key=lambda offer: offer.start or date.min, reverse=True)


def a101_detail(offer: Offer, page: str) -> Campaign:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    for node in tree.xpath("//script | //style | //noscript | //nav | //footer | //aside"):
        node.drop_tree()
    roots = tree.xpath("//main | //article")
    root = roots[0] if roots else tree
    headings = root.xpath(".//h1")
    title = text(headings[0]) if headings else offer.title
    # Product names, prices and recommendations follow the campaign conditions.
    parts = []
    if headings:
        headings[0].drop_tree()
    for value in root.itertext():
        line = clean(value)
        if line in {"Geçerli Ürünler", "Kampanyalı Ürünler", "Diğer Kampanyalar", "Benzer Kampanyalar"}:
            break
        if line and line not in {title, "Kampanya Koşulları"}:
            parts.append(line)
    content = "\n\n".join(parts)
    if not content:
        raise ValueError("Missing campaign conditions")
    start, end = period(content, offer.end)
    if not end and (match := _UNTIL.search(clean(content))):
        end = _stamp(match[1])
    images = tree.xpath("//meta[@property='og:image']/@content")
    image = offer.image or image_url(offer.url, [url for url in images if not url.endswith("/share-image.jpg")])
    return Campaign(title=title, content=content, url=offer.url, image=image,
                    startDate=start or offer.start, endDate=end)


class ShoppingReader(CampaignReader):
    catalog = SHOPPING
    candidate_limits = {"a101": 6}

    async def _list(self, source: str) -> list[Offer]:
        return await self._parse(a101_listing, source, await self._html(source))

    async def _article(self, card: Offer) -> Campaign:
        return await self._parse(a101_detail, card, await self._html(card.url))
