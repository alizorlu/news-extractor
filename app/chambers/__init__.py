"""Business associations and local chambers of commerce and industry."""

from urllib.parse import urlsplit

from app.institutions import Reader, news_router
from app.institutions.parsers import Card
from app.models import InstitutionArticle, InstitutionNews, UndatedArticle
from . import associations, regional
from .catalog import CHAMBERS


class ChamberNews(InstitutionNews):
    items: list[InstitutionArticle | UndatedArticle]


class ChamberReader(Reader):
    catalog = CHAMBERS
    response_model = ChamberNews
    keep_cross_posts = True

    @property
    def provider(self):
        return associations if self.slug in associations.LISTINGS else regional

    async def _list(self, source: str) -> list[Card]:
        return await self.provider.list_cards(self, source)

    async def _article(self, card: Card) -> InstitutionArticle:
        if card.content or urlsplit(card.url).path.lower().endswith(".pdf"):
            return await super()._article(card)
        return await self.provider.article(self, card)


router = news_router("/odalar", "Odalar", ChamberReader)
