"""Latest news from official automotive press rooms."""

from app.institutions import Reader, news_router
from app.institutions.feeds import download
from app.institutions.parsers import Card
from app.models import InstitutionArticle
from .catalog import AUTOMOTIVE
from .parsers import DOGUS_FEED, parse_automotive_detail, parse_automotive_listing, parse_dogus


class AutomotiveReader(Reader):
    catalog = AUTOMOTIVE

    async def _list(self, source: str) -> list[Card]:
        if self.slug == "dogusoto":
            data = await download(DOGUS_FEED, self.settings, "application/json", payload={"page": 1, "topRow": 12})
            return await self._parse(parse_dogus, data)
        return await self._parse(parse_automotive_listing, self.slug, source, await self._html(source))

    async def _article(self, card: Card) -> InstitutionArticle:
        if card.content:
            return await super()._article(card)
        return await self._parse(parse_automotive_detail, self.slug, card, await self._html(card.url))


router = news_router("/otomotiv", "Otomotiv", AutomotiveReader)
