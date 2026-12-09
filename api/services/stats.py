from __future__ import annotations

from sqlalchemy.orm import Session

from ..repositories.books import BookRepository
from ..repositories.categories import CategoryRepository
from ..repositories.runs import RunRepository
from ..schemas import RunOut, Stats, TopCategory
from .books import to_decimal


class StatsService:
    def __init__(self, session: Session):
        self.books = BookRepository(session)
        self.categories = CategoryRepository(session)
        self.runs = RunRepository(session)

    def compute(self) -> Stats:
        total, in_stock, avg, min_p, max_p = self.books.aggregates()
        dist = self.books.rating_distribution()
        last = self.runs.last()
        return Stats(
            total_books=total,
            total_categories=self.categories.count(),
            books_in_stock=in_stock,
            avg_price=to_decimal(avg),
            min_price=to_decimal(min_p),
            max_price=to_decimal(max_p),
            rating_distribution={str(n): dist.get(n, 0) for n in range(1, 6)},
            top_categories=[
                TopCategory(name=name, total_books=n, avg_price=to_decimal(a))
                for name, n, a in self.categories.top_by_books(5)
            ],
            last_run=RunOut.model_validate(last) if last else None,
        )
