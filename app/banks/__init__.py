"""Bank news and campaign directories."""

from app.institutions import news_router
from .news import BankReader


bank_router = news_router("/bankalar", "Bankalar", BankReader)
