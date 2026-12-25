"""Official political party news and announcements."""

from urllib.parse import quote

from app.institutions import Reader, news_router
from app.institutions.feeds import download
from app.institutions.parsers import Card
from app.models import InstitutionArticle
from .catalog import PARTIES
from .feeds import FEEDS, SAADET, parse_feed, saadet_detail
from .parsers import parse_party_detail, parse_party_listing


class PartyReader(Reader):
    catalog = PARTIES

    async def _list(self, source: str) -> list[Card]:
        if self.slug in FEEDS:
            data = await download(FEEDS[self.slug], self.settings, "application/json")
            return await self._parse(parse_feed, self.slug, source, data)
        return await self._parse(parse_party_listing, self.slug, source, await self._html(source))

    async def _article(self, card: Card) -> InstitutionArticle:
        if card.content:
            return await super()._article(card)
        if self.slug == "saadet":
            url = SAADET + "haber_detay&kod=" + quote(card.url.rsplit("/", 1)[1])
            return await self._parse(saadet_detail, card, await download(url, self.settings, "application/json"))
        return await self._parse(parse_party_detail, self.slug, card, await self._html(card.url))


router = news_router("/siyasipartiler", "Siyasi Partiler", PartyReader)
