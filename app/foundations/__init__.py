"""Official foundation news, press releases and announcements."""

from app.institutions import Reader, news_router
from app.institutions.parsers import Card
from app.models import InstitutionArticle, InstitutionNews, UndatedArticle
from . import aid, archives, education
from .catalog import FOUNDATIONS


class FoundationNews(InstitutionNews):
    items: list[InstitutionArticle | UndatedArticle]


class FoundationReader(Reader):
    catalog = FOUNDATIONS
    response_model = FoundationNews
    keep_cross_posts = True

    @property
    def provider(self):
        if self.slug in aid.LISTINGS:
            return aid
        if self.slug in {"tema", "iksv"}:
            return archives
        return education

    async def _list(self, source: str) -> list[Card]:
        return await self.provider.list_cards(self, source)

    async def _article(self, card: Card) -> InstitutionArticle:
        if card.content and card.published:
            return await super()._article(card)
        return await self.provider.article(self, card)


router = news_router("/vakiflar", "Vakıflar", FoundationReader)
