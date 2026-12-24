"""Official bank campaign lists and validity periods, without script execution."""

import json
import re
from dataclasses import dataclass
from datetime import date
from urllib.parse import urljoin, urlsplit

from lxml import html

from app.institutions import Reader
from app.institutions.feeds import download
from app.institutions.parsers import body_text, clean, image_url, published, text
from app.models import Campaign, CampaignList
from .catalog import ALTERNATIF_QUERY, CAMPAIGNS


VAKIF_KATILIM = (
    "https://www.vakifkatilim.com.tr/plugins/GetCampaignList?languageId=bf2689d9-071e-4a20-9450-b1dbdd39778f"
    "&pageType=1&page=1&pageItemSize=9&sectorId=&isPast=false"
)


@dataclass(frozen=True)
class Offer:
    url: str
    title: str
    image: str | None
    start: date | None
    end: date | None


def _date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        normalized = re.sub(r"\b(\d{1,2})-(\d{1,2})-(\d{4})\b", r"\1.\2.\3", value)
        stamp = published(normalized)
        return stamp.date() if stamp else None
    except ValueError:
        return None


_FULL_DATE = r"(?:\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{1,2} [a-zçğıöşü]+ \d{4})"
_RANGE = re.compile(rf"(?<!\d)({_FULL_DATE})\s*[-–—]\s*({_FULL_DATE})(?!\d)", re.I)
_SHORT_RANGE = re.compile(r"\b(\d{1,2})(?: ([a-zçğıöşü]+))?\s*[-–—]\s*(\d{1,2}) ([a-zçğıöşü]+) (\d{4})\b", re.I)
_START = re.compile(rf"kampanya başlangıç tarihi\s*:?\s*({_FULL_DATE})", re.I)
_END = re.compile(rf"kampanya,?\s+({_FULL_DATE})\s+tarihine kadar", re.I)


def period(value: str, end: date | None) -> tuple[date | None, date | None]:
    """Only infer omitted date parts from an explicit range, never from the current date."""
    value = clean(value)
    for match in _RANGE.finditer(value):
        first, last = map(_date, match.groups())
        if first and last and first <= last and (not end or last == end):
            return first, last
    for match in _SHORT_RANGE.finditer(value):
        day, month, last_day, last_month, year = match.groups()
        first = _date(f"{day} {month or last_month} {year}")
        last = _date(f"{last_day} {last_month} {year}")
        if first and last and first <= last and (not end or last == end):
            return first, last
    match = _START.search(value)
    start = _date(match[1]) if match else None
    return (None if start and end and start > end else start), end


def _ziraat_rows(slug: str, page: str) -> list[dict]:
    # SharePoint also renders campaignsfalse, the archive. Decode the active array only.
    name = "campaignstrue" if slug == "ziraat" else "campaigns"
    match = re.search(rf"\bvar\s+{name}\s*=\s*\{{[^;]*?\bitems\s*:\s*", page)
    if not match:
        return []
    rows, _ = json.JSONDecoder().raw_decode(page, match.end())
    # SiraNo and CampaignOrderNo are display priorities, not chronological order.
    valid = [row for row in rows if isinstance(row, dict) and str(row.get("ID")).isdecimal()]
    return sorted(valid, key=lambda row: int(row["ID"]), reverse=True)


def _html_rows(slug: str, page: str):
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    if slug == "ziraatkatilim":
        for node in tree.find_class("campaign-item-wrapper"):
            links = node.find_class("item-title")
            dates = node.find_class("campaign-date")
            if links and dates:
                yield {"link": links[0].get("href"), "title": text(links[0]), "end": text(dates[0]),
                       "image": node.xpath("string(.//img/@data-src)") or node.xpath("string(.//img/@src)")}
    else:
        for node in tree.find_class("camp-cell"):
            if any(text(tag) == "Eski" for tag in node.find_class("camp-cell__tag")):
                continue
            titles = node.xpath(".//h2")
            dates = node.find_class("camp-cell__date")
            if titles:
                link = node.get("href", "")
                yield {"link": "/tr" + link if link.startswith("/bireysel/") else link,
                       "title": text(titles[0]), "end": text(dates[0]) if dates else None,
                       "image": node.xpath("string(.//img/@src)")}


def _records(rows):
    if not isinstance(rows, list):
        raise ValueError("Invalid campaign list")
    return (row for row in rows if isinstance(row, dict))


def _rows(slug: str, data: bytes | str):
    if slug in {"ziraatkatilim", "emlakkatilim"}:
        yield from _html_rows(slug, data)
    elif slug in {"ziraat", "ziraatdinamik"}:
        for row in _ziraat_rows(slug, data):
            yield {"title": row.get("Title"), "link": row.get("Url"), "end": row.get("EndDate"),
                   "image": row.get("PublishingPageImage") or row.get("PublishingRollupImage")}
    elif slug == "vakifbank":
        for row in _records(json.loads(data)["data"]):
            yield {"title": row.get("title"), "link": row.get("link"), "end": row.get("lastDate"),
                   "start": row.get("startDate"), "image": row.get("detailimg1x") or row.get("img1x")}
    elif slug == "vakifkatilim":
        for row in _records(json.loads(data)["items"]):
            if isinstance(row.get("link"), str) and re.fullmatch(r"[\w-]+", row["link"]):
                yield {"title": row.get("title"), "link": f"/tr/kendim-icin/kampanyalar/detay/{row['link']}",
                       "image": row.get("image")}
    elif slug == "alternatifbank":
        rows = _records(json.loads(data)["data"]["list"])
        for row in sorted(rows, key=lambda item: item.get("orderDate") or "", reverse=True):
            if row.get("status"):
                yield {"title": row.get("title"), "link": row.get("slug"), "image": row.get("image"),
                       "start": row.get("startDate"), "end": row.get("endDate")}


def campaign_listing(slug: str, source: str, data: bytes | str) -> list[Offer]:
    offers = {}
    for row in _rows(slug, data):
        try:
            link = (row.get("link") or "").strip()
            title = clean(row.get("title") or "")
            target = urlsplit(urljoin(source, link))
            if not title or not link or target.scheme != "https" or target.netloc != urlsplit(source).netloc:
                continue
            url = target._replace(fragment="").geturl()
            if url == source or url in offers:
                continue
            image = image_url(source, [row.get("image") or ""])
            offers[url] = Offer(url, title, image, _date(row.get("start")), _date(row.get("end")))
        except (ValueError, TypeError, AttributeError):
            continue
    return list(offers.values())


_RICH_TEXT = "//div[@class='ms-rtestate-field' and contains(@id,'RichHtmlField')]"
_BODIES = {
    "ziraat": _RICH_TEXT,
    "ziraatdinamik": _RICH_TEXT,
    "ziraatkatilim": "//div[@class='body-content']",
    "emlakkatilim": "//main//div[@class='pd-rich']",
    "vakifbank": "//div[contains(@class,'subpage-banner')]//div[@class='searchContent']",
    "vakifkatilim": "//section[@id='kampanya-detaylari']//div[@class='col-lg-8'] | "
                    "//section[@id='kampanya-sartlari']//div[@class='mask-area']",
    "alternatifbank": "//div[@class='section-hero-single-description' or @class='notes-grid' or @class='html-content']",
}
_DATES = {
    "ziraatdinamik": "//div[@class='border-box__right']/span",
    "ziraatkatilim": "(//span[@class='campaign-date'])[1]",
    "vakifkatilim": "//div[@class='hero-content']//div[@class='text-color-primary']",
}


def campaign_detail(slug: str, offer: Offer, page: str) -> Campaign:
    tree = html.fromstring(page, parser=html.HTMLParser(no_network=True))
    parts = [body_text(node) for node in tree.xpath(_BODIES[slug])]
    content = "\n\n".join(dict.fromkeys(filter(None, parts)))
    if not content:
        raise ValueError("Missing campaign details")
    start, end = offer.start, offer.end
    if not start:
        dates = tree.xpath(_DATES[slug]) if slug in _DATES else []
        start, end = period(" ".join(map(text, dates)) if dates else content, None if dates else end)
        end = end or offer.end
    if slug == "emlakkatilim" and (explicit := _END.search(content)):
        end = _date(explicit[1]) or end
    return Campaign(title=offer.title, startDate=start, endDate=end,
                    listedEndDate=offer.end if offer.end != end else None, content=content,
                    image=offer.image, url=offer.url)


class CampaignReader(Reader):
    catalog = CAMPAIGNS
    response_model = CampaignList
    candidate_limits = {"vakifbank": 6, "vakifkatilim": 9, "ziraatkatilim": 9}

    async def _list(self, source: str) -> list[Offer]:
        if self.slug == "vakifbank":
            data = await download(source, self.settings, "application/json")
        elif self.slug == "vakifkatilim":
            data = await download(VAKIF_KATILIM, self.settings, "application/json")
        elif self.slug == "alternatifbank":
            data = await download(source, self.settings, "application/json", payload=ALTERNATIF_QUERY)
        else:
            data = await self._html(source)
        return await self._parse(campaign_listing, self.slug, source, data)

    def _select(self, lists):
        # Some banks pin older cards and expose start dates only on detail pages.
        # Bound the sample so a request never downloads an entire campaign archive.
        size = self.candidate_limits.get(self.slug, self.org.per_source)
        selected = {}
        for source, offers in zip(self.org.sources, lists):
            for offer in (offers or [])[:size]:
                selected.setdefault(offer.url, (source, offer))
        return list(selected.values())

    async def _article(self, card: Offer) -> Campaign:
        if self.slug == "vakifkatilim":
            page = (await download(card.url, self.settings, "text/html")).decode("utf-8-sig")
        else:
            page = await self._html(card.url)
        return await self._parse(campaign_detail, self.slug, card, page)

    @staticmethod
    def _sort_key(item: Campaign):
        return item.startDate or date.min
