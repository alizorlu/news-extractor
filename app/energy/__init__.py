"""Energy news and per-source announcements."""

from urllib.parse import urlsplit

from app.institutions import Reader, news_router
from app.institutions.parsers import Card
from app.models import EnergyNews, InstitutionArticle
from . import fuels, grid, utilities
from .catalog import ENERGY


class EnergyReader(Reader):
    catalog = ENERGY
    response_model = EnergyNews

    @property
    def provider(self):
        if self.slug in {"euas", "teias", "tedas", "epias", "tenmak"}:
            return grid
        if self.slug in {"botas", "tpao", "tupras", "petrolofisi", "opet", "socar"}:
            return fuels
        return utilities

    async def _list(self, source: str) -> list[Card]:
        return await self.provider.list_cards(self, source)

    async def _article(self, card: Card) -> InstitutionArticle:
        if (card.content and card.published) or urlsplit(card.url).path.lower().endswith(".pdf"):
            return await super()._article(card)
        return await self.provider.article(self, card)


router = news_router("/enerji", "Enerji", EnergyReader)
