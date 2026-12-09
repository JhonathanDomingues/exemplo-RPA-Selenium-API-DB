from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Book, Category


class CategoryRepository:
    def __init__(self, session: Session):
        self.s = session

    def get_or_create_many(self, names: set[str]) -> dict[str, Category]:
        """Devolve {nome: Category}, criando as que ainda não existem."""
        if not names:
            return {}
        existing = {c.name: c for c in self.s.scalars(select(Category).where(Category.name.in_(names)))}
        for name in names - existing.keys():
            cat = Category(name=name)
            self.s.add(cat)
            existing[name] = cat
        self.s.flush()
        return existing

    def list_with_stats(self) -> list[tuple[str, int, object]]:
        stmt = (
            select(Category.name, func.count(Book.id), func.avg(Book.price))
            .outerjoin(Book, Book.category_id == Category.id)
            .group_by(Category.id, Category.name)
            .order_by(Category.name)
        )
        return list(self.s.execute(stmt).all())

    def top_by_books(self, limit: int = 5) -> list[tuple[str, int, object]]:
        stmt = (
            select(Category.name, func.count(Book.id).label("n"), func.avg(Book.price))
            .join(Book, Book.category_id == Category.id)
            .group_by(Category.id, Category.name)
            .order_by(func.count(Book.id).desc(), Category.name)
            .limit(limit)
        )
        return list(self.s.execute(stmt).all())

    def count(self) -> int:
        return self.s.scalar(select(func.count(Category.id))) or 0
