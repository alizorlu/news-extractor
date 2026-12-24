"""Company disclosures from KAP's public Turkish feed."""

import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from time import monotonic

import aiohttp
from fastapi import HTTPException, Query, Request
from pydantic import BaseModel

from .config import Settings
from .fetcher import FetchError, PublicResolver, _read_body

ENDPOINT = "https://www.kap.org.tr/tr/api/disclosure/list/main"
TR = timezone(timedelta(hours=3))


class Disclosure(BaseModel):
    disclosureIndex: int
    companyTitle: str
    stockCodes: list[str]
    title: str
    summary: str | None
    disclosureClass: str
    publishDate: datetime
    url: str


class KapResponse(BaseModel):
    success: bool = True
    fromDate: date
    toDate: date
    fetchedAt: datetime
    total: int
    count: int
    hasMore: bool
    items: list[Disclosure]


def parse_feed(payload: bytes, start: date, end: date) -> list[Disclosure]:
    rows = json.loads(payload)
    if not isinstance(rows, list):
        raise ValueError("Invalid KAP response")
    items = {}
    for row in rows:
        d = row["disclosureBasic"]
        # Exchange notices can reference companies in relatedStocks.
        if d.get("isBlocked") or d.get("fundType") or not d.get("stockCode") or d.get("disclosureClass") == "DUY":
            continue
        codes = [code.strip().upper() for code in d["stockCode"].split(",") if code.strip()]
        stamp = datetime.strptime(d["publishDate"], "%d.%m.%Y %H:%M:%S").replace(tzinfo=TR)
        if not codes or not start <= stamp.date() <= end:
            continue
        index = int(d["disclosureIndex"])
        items[index] = Disclosure(
            disclosureIndex=index, companyTitle=d["companyTitle"], stockCodes=codes,
            title=d["title"], summary=d.get("summary") or None,
            disclosureClass=d["disclosureClass"], publishDate=stamp,
            url=f"https://www.kap.org.tr/tr/Bildirim/{index}",
        )
    return sorted(items.values(), key=lambda item: item.disclosureIndex, reverse=True)


async def download(settings: Settings, start: date, end: date) -> list[Disclosure]:
    params = {
        "fromDate": start.strftime("%d.%m.%Y"), "toDate": end.strftime("%d.%m.%Y"),
        "memberTypes": ["IGS"], "disclosureTypes": None, "mkkMemberOid": None,
    }
    resolver = PublicResolver()
    try:
        async with aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(resolver=resolver),
            timeout=aiohttp.ClientTimeout(total=settings.fetch_timeout_seconds),
            headers={"User-Agent": settings.user_agent, "Accept-Language": "tr", "Accept-Encoding": "gzip, deflate"},
            auto_decompress=False, trust_env=False,
        ) as session:
            async with session.post(ENDPOINT, json=params, allow_redirects=False) as response:
                if response.status != 200:
                    raise ValueError("KAP request failed")
                payload = await _read_body(response, settings.max_html_bytes)
        return await asyncio.to_thread(parse_feed, payload, start, end)
    finally:
        await resolver.close()


class KapFeed:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.lock = asyncio.Lock()
        self.key = None
        self.expires = 0.0

    async def get(self, start: date, end: date):
        # Coalesce concurrent requests and retain just one date range.
        async with asyncio.timeout(self.settings.fetch_timeout_seconds):
            async with self.lock:
                if self.key != (start, end) or monotonic() >= self.expires:
                    self.items = await download(self.settings, start, end)
                    self.fetched = datetime.now(timezone.utc)
                    self.key = (start, end)
                    self.expires = monotonic() + 30
                return self.fetched, self.items


async def kap_news(
    request: Request,
    symbol: str | None = Query(None, pattern="^[a-zA-Z0-9]{1,16}$"),
    fromDate: date | None = None,
    toDate: date | None = None,
    limit: int = Query(50, ge=1, le=200),
    afterId: int | None = Query(None, ge=0, description="Newer disclosures in ascending ID order."),
) -> KapResponse:
    """Company disclosures with summaries and links. Dates are inclusive, in Turkish time."""
    today = datetime.now(TR).date()
    end = toDate or today
    start = fromDate or end - timedelta(days=min(2, end.toordinal() - 1))
    if end > today or not 0 <= (end - start).days < 7:
        raise HTTPException(422, detail={"code": "invalid_range", "message": "Use up to 7 days ending by today."})
    try:
        fetched, rows = await request.app.state.kap.get(start, end)
    except TimeoutError:
        raise HTTPException(504, detail={"code": "kap_timeout", "message": "KAP timed out."}) from None
    except (aiohttp.ClientError, FetchError, ValueError, KeyError, TypeError, AttributeError, OSError):
        raise HTTPException(502, detail={"code": "kap_failed", "message": "Could not read KAP disclosures."}) from None
    if symbol:
        rows = [item for item in rows if symbol.upper() in item.stockCodes]
    if afterId is not None:
        rows = [item for item in reversed(rows) if item.disclosureIndex > afterId]
    return KapResponse(fromDate=start, toDate=end, fetchedAt=fetched, total=len(rows),
                       count=min(len(rows), limit), hasMore=len(rows) > limit, items=rows[:limit])
