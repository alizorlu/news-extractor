"""Institution directory and bounded, source-specific news aggregation."""

import asyncio
from datetime import datetime
from time import monotonic
from urllib.parse import urlsplit

import aiohttp
import anyio
from anyio import to_process
from fastapi import APIRouter, HTTPException, Request
from lxml import etree

from app.fetcher import FetchError, fetch_html
from app.models import CampaignList, ErrorResponse, InstitutionArticle, InstitutionDirectory, InstitutionInfo, InstitutionNews
from app.pdf import pdf_text
from .catalog import CATALOG, Institution
from .feeds import download, feed_url, parse_feed
from .parsers import Card, parse_detail, parse_listing


class Reader:
    catalog = CATALOG
    response_model = InstitutionNews
    keep_cross_posts = False

    def __init__(self, slug: str, request: Request):
        self.slug = slug
        self.org = self.catalog[slug]
        self.settings = request.app.state.settings
        self.limiter = request.app.state.parser_limiter
        self.slots = asyncio.Semaphore(3)
        self.timed_out = False
        self.blocked = False

    async def _html(self, url: str, *, max_bytes: int | None = None) -> str:
        page = await fetch_html(
            url, timeout_seconds=self.settings.fetch_timeout_seconds, max_bytes=max_bytes or self.settings.max_html_bytes,
            max_redirects=0, user_agent=self.settings.user_agent,
        )
        return page.html

    async def _parse(self, func, *args):
        with anyio.fail_after(self.settings.extraction_timeout_seconds):
            return await to_process.run_sync(func, *args, cancellable=True, limiter=self.limiter)

    async def _list(self, source: str) -> list[Card]:
        if self.slug in {"who", "danistay"}:
            data = await download(feed_url(self.slug, source), self.settings, "application/json")
            return await self._parse(parse_feed, self.slug, data)
        return await self._parse(parse_listing, self.slug, source, await self._html(source))

    async def _article(self, card: Card) -> InstitutionArticle:
        content = card.content
        if urlsplit(card.url).path.lower().endswith(".pdf"):
            try:
                data = await download(card.url, self.settings, "application/pdf")
                async with self.limiter:
                    content = await pdf_text(data) or content
            except (FetchError, aiohttp.ClientError, OSError):
                if not content:
                    raise
            if not content:
                raise ValueError("PDF contains no readable text")
        if content and card.published:
            return InstitutionArticle(title=card.title, publishDate=card.published.date(),
                                      content=content, url=card.url, image=card.image)
        return await self._parse(parse_detail, self.slug, card, await self._html(card.url))

    async def _attempt(self, operation, arg):
        async with self.slots:
            for attempt in range(2):
                try:
                    return await operation(arg)
                except FetchError as exc:
                    self.timed_out |= exc.status_code == 504
                    self.blocked |= exc.upstream_status == 403
                    if attempt or exc.code not in {"fetch_failed", "fetch_timeout"}:
                        return None
                except TimeoutError:
                    self.timed_out = True
                    return None
                except (aiohttp.ClientError, OSError, ValueError, KeyError, TypeError, etree.ParserError):
                    return None

    def _select(self, lists):
        # Select per category before merging, so a busy source cannot crowd out the others.
        selected = {}
        for source, cards, size in zip(self.org.sources, lists, self.org.source_limits, strict=True):
            for card in (cards or [])[:size]:
                key = (source, card.url) if self.keep_cross_posts else card.url
                selected.setdefault(key, (source, card))
        entries = sorted(selected.values(), key=lambda pair: pair[1].published or datetime.min, reverse=True)
        return entries[:self.org.limit]

    @staticmethod
    def _sort_key(item):
        # ISO dates retain their order even with month-only precision. Undated items go last.
        return str(item.publishDate or "")

    async def read(self) -> InstitutionNews | CampaignList:
        stories = {}
        try:
            async with asyncio.timeout(self.settings.fetch_timeout_seconds + self.settings.extraction_timeout_seconds):
                lists = await asyncio.gather(*(self._attempt(self._list, source) for source in self.org.sources))
                entries = self._select(lists)

                # A story can head multiple archives. Fetch its detail just once.
                groups = {}
                for i, (source, card) in enumerate(entries):
                    _, positions = groups.setdefault(card.url, (card, []))
                    positions.append((i, source))

                async def collect(card, positions):
                    article = await self._attempt(self._article, card)
                    if article:
                        for index, source in positions:
                            stories[index] = (article.model_copy(update={"sourceUrl": source})
                                              if len(self.org.sources) > 1 else article)

                await asyncio.gather(*(collect(*group) for group in groups.values()))
        except TimeoutError:
            self.timed_out = True
        if not stories:
            if self.blocked:
                raise HTTPException(502, detail={
                    "code": "source_blocked", "message": "The news site refused access.", "upstreamStatus": 403,
                })
            if self.timed_out:
                raise HTTPException(504, detail={"code": "source_timeout", "message": "News source timed out."})
            raise HTTPException(502, detail={"code": "source_failed", "message": "Could not read news."})
        # Preserve stable source order for ties, regardless of download completion order.
        items = [stories[i] for i in sorted(stories)]
        items = sorted(items, key=self._sort_key, reverse=True)[:self.org.limit]
        return self.response_model(count=len(items), items=items)


def news_endpoint(slug: str, reader: type[Reader]):
    key = reader, slug

    async def news(request: Request):
        state = request.app.state
        try:
            state.request_limiter.acquire_nowait()
        except anyio.WouldBlock:
            raise HTTPException(503, detail={"code": "busy", "message": "Retry shortly."},
                                headers={"Retry-After": "2"}) from None
        try:
            async with state.feed_locks.setdefault(key, anyio.Lock()):
                cached = state.feed_cache.get(key)
                if cached and cached[0] > monotonic():
                    return cached[1]
                result = await reader(slug, request).read()
                if result.count == reader.catalog[slug].limit:
                    state.feed_cache[key] = (monotonic() + 30, result)
                return result
        finally:
            state.request_limiter.release()

    return news


def directory_items(prefix: str, catalog: dict[str, Institution]) -> list[InstitutionInfo]:
    return [
        InstitutionInfo(slug=slug, name=org.name, endpoint=f"{prefix}/{slug}",
                        sources=list(org.sources), perSource=org.per_source, limit=org.limit)
        for slug, org in catalog.items()
    ]


def news_router(
    prefix: str, tag: str, reader: type[Reader], *, aliases: dict[str, str] | None = None,
) -> APIRouter:
    routes = APIRouter(prefix=prefix, tags=[tag])
    catalog: dict[str, Institution] = reader.catalog

    @routes.get("", summary=f"Desteklenen {tag.lower()}")
    async def directory() -> InstitutionDirectory:
        items = directory_items(prefix, catalog)
        return InstitutionDirectory(count=len(items), items=items)

    routes.add_api_route("/", directory, methods=["GET"], include_in_schema=False)
    for alias, slug in (aliases or {}).items():
        routes.add_api_route(f"/{alias}", news_endpoint(slug, reader), methods=["GET"], include_in_schema=False,
                             response_model=reader.response_model)
    for slug, org in catalog.items():
        routes.add_api_route(
            f"/{slug}", news_endpoint(slug, reader), methods=["GET"], name=f"{slug}_news",
            response_model=reader.response_model,
            summary=f"{org.name} — son {org.limit} kayıt",
            description="\n\n".join(org.sources),
            responses={status: {"model": ErrorResponse} for status in (401, 502, 503, 504)},
        )
    return routes


router = news_router("/kurumlar", "Kurumlar", Reader)
