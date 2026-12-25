"""Official union news under both the plural and singular routes."""

from app.institutions import Reader, news_router
from app.institutions.parsers import Card
from app.models import InstitutionArticle
from . import archives, news
from .catalog import UNIONS


class UnionReader(Reader):
    catalog = UNIONS
    keep_cross_posts = True

    @property
    def provider(self):
        return archives if self.slug in archives.LISTINGS else news

    async def _list(self, source: str) -> list[Card]:
        return await self.provider.list_cards(self, source)

    async def _article(self, card: Card) -> InstitutionArticle:
        return await self.provider.article(self, card)


router = news_router("/sendikalar", "Sendikalar", UnionReader)
alias_router = news_router("/sendika", "Sendikalar", UnionReader)
