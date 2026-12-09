from __future__ import annotations

import math
from decimal import Decimal

from sqlalchemy.orm import Session

from ..errors import NotFound
from ..models import Book
from ..repositories.books import BookFilters, BookRepository
from ..repositories.categories import CategoryRepository
from ..schemas import BookDetail, BookOut, BookPage, CategoryOut, PricePoint


def to_decimal(value) -> Decimal | None:
    """AVG volta float no SQLite e Decimal no Postgres; normaliza para Decimal(2 casas)."""
    if value is None:
        return None
    return Decimal(str(value)).quantize(Decimal("0.01"))


def book_out(b: Book) -> BookOut:
    return BookOut(
        upc=b.upc,
        title=b.title,
        price=b.price,
        availability=b.availability,
        stock=b.stock,
        rating=b.rating,
        category=b.category.name,
        image_url=b.image_url,
        url=b.url,
        updated_at=b.updated_at,
    )


class BookService:
    def __init__(self, session: Session):
        self.books = BookRepository(session)
        self.categories = CategoryRepository(session)

    def search(self, f: BookFilters, page: int, page_size: int) -> BookPage:
        rows, total = self.books.search(f, (page - 1) * page_size, page_size)
        return BookPage(
            items=[book_out(b) for b in rows],
            total=total,
            page=page,
            page_size=page_size,
            pages=math.ceil(total / page_size) if total else 0,
        )

    def detail(self, upc: str) -> BookDetail:
        b = self.books.get_by_upc(upc, with_history=True)
        if b is None:
            raise NotFound(f"Livro com UPC '{upc}' não encontrado.")
        return BookDetail(
            **book_out(b).model_dump(),
            description=b.description,
            first_seen_at=b.first_seen_at,
            price_history=[PricePoint.model_validate(p) for p in b.price_history],
        )

    def categories_with_stats(self) -> list[CategoryOut]:
        return [
            CategoryOut(name=name, total_books=n, avg_price=to_decimal(avg))
            for name, n, avg in self.categories.list_with_stats()
        ]
