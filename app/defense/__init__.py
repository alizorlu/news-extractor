"""Official defense industry announcements."""

import re
from dataclasses import replace

from app.fetcher import FetchError
from app.institutions import Reader, news_router
from app.institutions.feeds import download
from app.institutions.parsers import Card
from app.models import InstitutionArticle
from .catalog import DEFENSE
from .parsers import ASFAT_FEED, AsfatCard, asfat_detail, parse_asfat, parse_defense_detail, parse_defense_listing


class DefenseReader(Reader):
    catalog = DEFENSE

    async def _list(self, source: str) -> list[Card]:
        if self.slug == "asfat":
            data = await download(ASFAT_FEED, self.settings, "application/json")
            return await self._parse(parse_asfat, data)
        return await self._parse(parse_defense_listing, self.slug, source, await self._html(source))

    async def _article(self, card: Card) -> InstitutionArticle:
        if isinstance(card, AsfatCard):
            data = await download(card.body_url, self.settings, "text/html") if card.body_url else b""
            return await self._parse(asfat_detail, card, data)
        if self.slug == "alp":
            return await self._alp_article(card)
        # Baykar embeds full-size images in the article HTML.
        limit = self.settings.max_baykar_html_bytes if self.slug == "baykar" else None
        page = await self._html(card.url, max_bytes=limit)
        return await self._parse(parse_defense_detail, self.slug, card, page)

    async def _alp_article(self, card: Card) -> InstitutionArticle:
        try:
            page = await self._html(card.url)
        except FetchError as exc:
            if exc.code != "too_many_redirects" or not card.published:
                raise
            # Some archive links redirect to an error page. The Turkish edition
            # can be the paired next ID; never accept it without an exact title match.
            match = re.fullmatch(r"https://www\.alp\.com\.tr/Haberler/Detay/(\d{1,9})\?tip=2", card.url)
            if match:
                alternate = replace(card, url=f"https://www.alp.com.tr/Haberler/Detay/{int(match[1]) + 1}?tip=1")
                try:
                    page = await self._html(alternate.url)
                    return await self._parse(parse_defense_detail, self.slug, alternate, page)
                except (FetchError, ValueError):
                    pass
            return InstitutionArticle(title=card.title, publishDate=card.published.date(), url=card.url,
                                      image=card.image, content="", contentSource="listing_only")
        return await self._parse(parse_defense_detail, self.slug, card, page)


router = news_router("/savunmasanayi", "Savunma Sanayisi", DefenseReader)
