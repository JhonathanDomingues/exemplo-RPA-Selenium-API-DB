from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from ..models import Book, Category, PriceHistory


@dataclass(frozen=True)
class BookFilters:
    categoria: str | None = None
    preco_min: Decimal | None = None
    preco_max: Decimal | None = None
    nota_min: int | None = None
    em_estoque: bool | None = None
    busca: str | None = None


class BookRepository:
    def __init__(self, session: Session):
        self.s = session

    def get_many_by_upc(self, upcs: list[str]) -> dict[str, Book]:
        if not upcs:
            return {}
        return {b.upc: b for b in self.s.scalars(select(Book).where(Book.upc.in_(upcs)))}

    def get_by_upc(self, upc: str, with_history: bool = False) -> Book | None:
        stmt = select(Book).where(Book.upc == upc)
        if with_history:
            stmt = stmt.options(selectinload(Book.price_history))
        return self.s.scalars(stmt).first()

    def add(self, book: Book) -> None:
        self.s.add(book)

    def add_price_point(self, point: PriceHistory) -> None:
        self.s.add(point)

    def _apply_filters(self, stmt: Select, f: BookFilters) -> Select:
        if f.categoria:
            stmt = stmt.join(Category, Book.category_id == Category.id).where(
                func.lower(Category.name) == f.categoria.lower()
            )
        if f.preco_min is not None:
            stmt = stmt.where(Book.price >= f.preco_min)
        if f.preco_max is not None:
            stmt = stmt.where(Book.price <= f.preco_max)
        if f.nota_min is not None:
            stmt = stmt.where(Book.rating >= f.nota_min)
        if f.em_estoque is True:
            stmt = stmt.where(Book.stock > 0)
        elif f.em_estoque is False:
            stmt = stmt.where(Book.stock == 0)
        if f.busca:
            # LIKE com lower() funciona igual em Postgres e SQLite.
            stmt = stmt.where(func.lower(Book.title).contains(f.busca.lower(), autoescape=True))
        return stmt

    def search(self, f: BookFilters, offset: int, limit: int) -> tuple[list[Book], int]:
        base = self._apply_filters(select(Book.id), f)
        total = self.s.scalar(select(func.count()).select_from(base.subquery())) or 0
        stmt = self._apply_filters(select(Book), f).order_by(Book.title, Book.id).offset(offset).limit(limit)
        return list(self.s.scalars(stmt).unique()), total

    def aggregates(self) -> tuple[int, int, object, object, object]:
        row = self.s.execute(
            select(
                func.count(Book.id),
                func.count(Book.id).filter(Book.stock > 0),
                func.avg(Book.price),
                func.min(Book.price),
                func.max(Book.price),
            )
        ).one()
        return tuple(row)  # type: ignore[return-value]

    def rating_distribution(self) -> dict[int, int]:
        rows = self.s.execute(select(Book.rating, func.count(Book.id)).group_by(Book.rating)).all()
        return {int(r): int(n) for r, n in rows}
