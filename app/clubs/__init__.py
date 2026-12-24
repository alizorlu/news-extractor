"""Club pages use the same bounded aggregation and JSON contract as institutions."""

import asyncio

from app.institutions import Reader, news_router
from app.institutions.feeds import download
from app.institutions.parsers import Card
from app.models import InstitutionArticle
from .catalog import CLUBS
from .parsers import parse_club_detail, parse_club_listing, parse_eyupspor


class ClubReader(Reader):
    catalog = CLUBS

    async def _list(self, source: str) -> list[Card]:
        if self.slug == "eyupspor":
            url = f"https://www.eyupspor.org.tr/api/news?page=1&per_page={self.org.per_source}"
            return await self._parse(parse_eyupspor, source, await download(url, self.settings, "application/json"))
        cards = await self._parse(parse_club_listing, self.slug, source, await self._html(source))
        # Galatasaray occasionally returns HTTP 200 without any category cards.
        if cards or self.slug != "galatasaray":
            return cards
        await asyncio.sleep(0.5)
        return await self._parse(parse_club_listing, self.slug, source, await self._html(source))

    async def _article(self, card: Card) -> InstitutionArticle:
        if card.content:
            return await super()._article(card)
        return await self._parse(parse_club_detail, self.slug, card, await self._html(card.url))


router = news_router("/kulupler", "Kulüpler", ClubReader)
