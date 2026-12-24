"""Holding directory and the latest three announcements per company."""

from app.institutions import Reader, news_router
from app.institutions.feeds import download
from app.institutions.parsers import Card
from app.models import InstitutionArticle
from .catalog import HOLDINGS
from .feeds import ALARKO, CALIK, CALIK_QUERY, DOGAN, parse_feed
from .parsers import parse_holding_detail, parse_holding_listing


class HoldingReader(Reader):
    catalog = HOLDINGS

    async def _list(self, source: str) -> list[Card]:
        if self.slug == "oyak":
            data = await download(source, self.settings, "application/json")
        elif self.slug == "alarko":
            data = await download(ALARKO, self.settings, "application/json")
        elif self.slug == "dogan":
            # The CMS selects its news section from the referring page.
            data = await download(DOGAN, self.settings, "application/json", form={"currentPageNumber": "1"},
                                  referer=source)
        elif self.slug == "calik":
            data = await download(CALIK, self.settings, "application/json", payload=CALIK_QUERY)
        elif self.slug == "koc":
            data = await self._html(source)
        else:
            return await self._parse(parse_holding_listing, self.slug, source, await self._html(source))
        return await self._parse(parse_feed, self.slug, source, data)

    async def _article(self, card: Card) -> InstitutionArticle:
        if card.content:
            return await super()._article(card)
        return await self._parse(parse_holding_detail, self.slug, card, await self._html(card.url))


router = news_router("/holdingler", "Holdingler", HoldingReader, aliases={"sabanci": "sabancı", "yildiz": "yıldız"})
