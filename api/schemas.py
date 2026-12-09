"""Contratos de entrada e saída (Pydantic v2), com exemplos para o OpenAPI."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PlainSerializer

RunStatus = Literal["running", "success", "failed"]


def _as_utc(value: datetime) -> datetime:
    # SQLite devolve datetimes sem fuso; tudo é gravado em UTC, então o fuso é explicitado na saída.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


UtcDateTime = Annotated[datetime, AfterValidator(_as_utc)]


# Dinheiro é Decimal no domínio e no banco; no JSON de saída vira número com 2 casas.
Money = Annotated[
    Decimal,
    PlainSerializer(lambda v: float(Decimal(v).quantize(Decimal("0.01"))), return_type=float, when_used="json"),
]


# ---------- ingestão ----------


class BookIn(BaseModel):
    upc: str = Field(min_length=1, max_length=32, examples=["a22124811bfa8350"])
    title: str = Field(min_length=1, max_length=500, examples=["It's Only the Himalayas"])
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2, examples=["45.17"])
    availability: str = Field(max_length=120, examples=["In stock (19 available)"])
    stock: int = Field(ge=0, examples=[19])
    rating: int = Field(ge=1, le=5, examples=[2])
    category: str = Field(min_length=1, max_length=120, examples=["Travel"])
    description: str | None = None
    image_url: str | None = Field(default=None, max_length=500)
    url: str | None = Field(default=None, max_length=500)


class IngestRequest(BaseModel):
    run_id: int | None = Field(default=None, description="Run ao qual o histórico de preço será associado.")
    books: list[BookIn] = Field(min_length=1, max_length=1000)

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "run_id": 1,
                    "books": [
                        {
                            "upc": "a22124811bfa8350",
                            "title": "It's Only the Himalayas",
                            "price": "45.17",
                            "availability": "In stock (19 available)",
                            "stock": 19,
                            "rating": 2,
                            "category": "Travel",
                            "description": "Wherever you go, whatever you do...",
                            "image_url": "https://books.toscrape.com/media/cache/6d/41/6d41.jpg",
                            "url": "https://books.toscrape.com/catalogue/its-only-the-himalayas_981/index.html",
                        }
                    ],
                }
            ]
        }
    )


class IngestResult(BaseModel):
    received: int = Field(examples=[20])
    new: int = Field(examples=[18])
    updated: int = Field(examples=[1])
    unchanged: int = Field(examples=[1])


# ---------- runs ----------


class RunCreate(BaseModel):
    source: str = Field(default="books.toscrape.com", max_length=200)


class RunUpdate(BaseModel):
    status: RunStatus | None = None
    items_new: int | None = Field(default=None, ge=0)
    items_updated: int | None = Field(default=None, ge=0)
    items_unchanged: int | None = Field(default=None, ge=0)
    error: str | None = None

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"status": "success", "items_new": 20, "items_updated": 0, "items_unchanged": 0}]
        }
    )


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    started_at: UtcDateTime
    finished_at: UtcDateTime | None
    status: RunStatus
    items_new: int
    items_updated: int
    items_unchanged: int
    error: str | None


class RunPage(BaseModel):
    items: list[RunOut]
    total: int


# ---------- consulta ----------


class PricePoint(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    price: Money
    collected_at: UtcDateTime
    run_id: int | None


class BookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    upc: str
    title: str
    price: Money
    availability: str
    stock: int
    rating: int
    category: str
    image_url: str | None
    url: str | None
    updated_at: UtcDateTime


class BookDetail(BookOut):
    description: str | None
    first_seen_at: UtcDateTime
    price_history: list[PricePoint]


class BookPage(BaseModel):
    items: list[BookOut]
    total: int = Field(examples=[1000])
    page: int = Field(examples=[1])
    page_size: int = Field(examples=[20])
    pages: int = Field(examples=[50])


class CategoryOut(BaseModel):
    name: str
    total_books: int
    avg_price: Money | None


class TopCategory(BaseModel):
    name: str
    total_books: int
    avg_price: Money | None


class Stats(BaseModel):
    total_books: int
    total_categories: int
    books_in_stock: int
    avg_price: Money | None
    min_price: Money | None
    max_price: Money | None
    rating_distribution: dict[str, int] = Field(examples=[{"1": 226, "2": 196, "3": 203, "4": 179, "5": 196}])
    top_categories: list[TopCategory]
    last_run: RunOut | None


class HealthOut(BaseModel):
    status: str = Field(examples=["ok"])
    database: str = Field(examples=["ok"])


class ErrorBody(BaseModel):
    code: str = Field(examples=["not_found"])
    message: str = Field(examples=["Livro não encontrado."])
    details: list | dict | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody
