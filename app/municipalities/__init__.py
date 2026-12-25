"""Metropolitan municipality news and announcements."""

from app.institutions import Reader, news_router
from app.institutions.feeds import download
from app.institutions.parsers import Card
from app.models import InstitutionArticle
from .catalog import MUNICIPALITIES
from .parsers import parse_ibb_feed, parse_municipality_detail, parse_municipality_listing


class MunicipalityReader(Reader):
    catalog = MUNICIPALITIES

    async def _list(self, source: str) -> list[Card]:
        if self.slug == "istanbulbb":
            data = await download(source, self.settings, "application/json")
            return await self._parse(parse_ibb_feed, source, data)
        return await self._parse(parse_municipality_listing, self.slug, source, await self._html(source))

    async def _article(self, card: Card) -> InstitutionArticle:
        if card.content:
            return await super()._article(card)
        return await self._parse(parse_municipality_detail, self.slug, card, await self._html(card.url))


router = news_router("/belediyeler", "Belediyeler", MunicipalityReader)
