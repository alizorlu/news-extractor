"""Public request/response schema. Timestamps remain source-faithful strings."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class InstitutionArticle(BaseModel):
    title: str
    publishDate: date | Annotated[str, Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]
    content: str
    image: str | None
    url: str
    sourceUrl: str | None = Field(default=None, exclude_if=lambda value: value is None)
    contentSource: Literal["listing_summary", "image_only", "listing_only"] | None = Field(
        default=None, exclude_if=lambda value: value is None,
        description="Tam metin yerine liste özeti, sadece görsel veya yalnızca liste bilgileri döndüğünde belirtilir.",
    )


class InstitutionNews(BaseModel):
    success: Literal[True] = True
    count: int
    items: list[InstitutionArticle]


class UndatedArticle(InstitutionArticle):
    publishDate: None = Field(description="Kaynak yayın tarihi vermiyorsa null.")


class EnergyNews(InstitutionNews):
    items: list[InstitutionArticle | UndatedArticle]


class BankArticle(InstitutionArticle):
    publishDate: date | None = Field(description="Kaynak yayın tarihi vermiyorsa null.")


class BankNews(InstitutionNews):
    items: list[BankArticle]


class Campaign(BaseModel):
    title: str
    startDate: date | None = Field(description="Kampanyanın başlangıcı; belirtilmemişse null.")
    endDate: date | None = Field(description="Kampanyanın bitişi; belirtilmemişse null.")
    listedEndDate: date | None = Field(default=None, exclude_if=lambda value: value is None,
                                       description="Yalnızca liste ve koşullar farklı bitiş tarihleri veriyorsa.")
    content: str
    image: str | None
    url: str
    sourceUrl: str | None = Field(default=None, exclude_if=lambda value: value is None)


class CampaignList(BaseModel):
    success: Literal[True] = True
    count: int
    items: list[Campaign]


class InstitutionInfo(BaseModel):
    slug: str
    name: str
    endpoint: str
    sources: list[str]
    perSource: int | list[int] = Field(description="Ortak sınır veya sources sırasıyla her listenin sınırı.")
    limit: int


class InstitutionDirectory(BaseModel):
    success: Literal[True] = True
    count: int
    items: list[InstitutionInfo]


class CategoryDirectory(BaseModel):
    success: Literal[True] = True
    count: int
    items: list[str]


class ExtractRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: HttpUrl = Field(description="Public HTTP(S) news article URL; ports 80 and 443 only.")
    language: str | None = Field(
        default="tr", pattern=r"^[a-z]{2}$",
        description="Two-letter language code; null uses article metadata/autodetection.",
    )


class Attempt(BaseModel):
    extractor: Literal["newspaper4k", "custom", "trafilatura"]
    status: Literal["accepted", "rejected", "error"]
    reason: str | None = None
    charCount: int = Field(ge=0)
    wordCount: int = Field(ge=0)


class ExtractResponse(BaseModel):
    success: Literal[True] = True
    url: str
    resolvedUrl: str
    title: str | None
    description: str | None
    image: str | None
    publishDate: str | None = Field(
        description="Explicit publication date only. Date-only or source timezone is preserved."
    )
    modifiedDate: str | None
    content: str = Field(description="Extracted article body, plain text with paragraph breaks.")
    authors: list[str]
    publisher: str | None
    language: str | None
    extractor: Literal["newspaper4k", "custom", "trafilatura"]
    fallbackUsed: bool
    fallbackReason: str | None
    wordCount: int = Field(ge=0)
    charCount: int = Field(ge=0)
    attempts: list[Attempt]
    warnings: list[str]
    fieldSources: dict[str, str]
    publishDateSource: str | None
    publishDatePrecision: Literal["date", "datetime"] | None
    fetchedAt: str
    durationMs: int = Field(ge=0)


class ErrorDetail(BaseModel):
    code: str
    message: str
    attempts: list[Attempt] | None = None
    upstreamStatus: int | None = None


class ErrorResponse(BaseModel):
    detail: ErrorDetail
