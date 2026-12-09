"""Upsert idempotente de livros por UPC.

Cada item recebe um hash SHA-256 do conteúdo canônico. Comparando o hash com o
que está gravado, o item é classificado como:

- **new**: UPC ainda não existia;
- **updated**: UPC existia e algum campo mudou;
- **unchanged**: nada mudou (nenhuma escrita é feita).

Reenviar o mesmo lote, portanto, não duplica nada e só gera `unchanged`.
O histórico de preço recebe uma linha na criação e a cada mudança de preço.
"""
from __future__ import annotations

import hashlib
import json
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..errors import Conflict, NotFound
from ..models import Book, PriceHistory, utcnow
from ..repositories.books import BookRepository
from ..repositories.categories import CategoryRepository
from ..repositories.runs import RunRepository
from ..schemas import BookIn, IngestRequest, IngestResult

HASHED_FIELDS = ("title", "price", "availability", "stock", "rating", "category", "description", "image_url", "url")


def content_hash(item: BookIn) -> str:
    data = item.model_dump(include=set(HASHED_FIELDS))
    # Normaliza o preço: "45.1" e "45.10" devem gerar o mesmo hash.
    data["price"] = str(Decimal(data["price"]).quantize(Decimal("0.01")))
    canonical = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class IngestService:
    def __init__(self, session: Session):
        self.s = session
        self.books = BookRepository(session)
        self.categories = CategoryRepository(session)
        self.runs = RunRepository(session)

    def ingest(self, req: IngestRequest) -> IngestResult:
        if req.run_id is not None and self.runs.get(req.run_id) is None:
            raise NotFound(f"Run {req.run_id} não encontrado.")

        # Deduplica dentro do lote: se o mesmo UPC vier duas vezes, vale o último.
        items: dict[str, BookIn] = {b.upc: b for b in req.books}
        existing = self.books.get_many_by_upc(list(items))
        cats = self.categories.get_or_create_many({b.category for b in items.values()})

        new = updated = unchanged = 0
        now = utcnow()
        for upc, item in items.items():
            digest = content_hash(item)
            price = Decimal(item.price).quantize(Decimal("0.01"))
            book = existing.get(upc)
            if book is None:
                book = Book(
                    upc=upc,
                    category=cats[item.category],
                    content_hash=digest,
                    first_seen_at=now,
                    updated_at=now,
                    **self._fields(item, price),
                )
                self.books.add(book)
                book.price_history.append(PriceHistory(price=price, collected_at=now, run_id=req.run_id))
                new += 1
            elif book.content_hash == digest:
                unchanged += 1
            else:
                price_changed = Decimal(book.price).quantize(Decimal("0.01")) != price
                for k, v in self._fields(item, price).items():
                    setattr(book, k, v)
                book.category = cats[item.category]
                book.content_hash = digest
                book.updated_at = now
                if price_changed:
                    self.books.add_price_point(
                        PriceHistory(book_id=book.id, price=price, collected_at=now, run_id=req.run_id)
                    )
                updated += 1
        try:
            self.s.flush()
        except IntegrityError as exc:  # corrida entre dois ingestores com o mesmo UPC novo
            self.s.rollback()
            raise Conflict("Conflito de escrita concorrente; reenvie o lote.") from exc

        return IngestResult(received=len(req.books), new=new, updated=updated, unchanged=unchanged)

    @staticmethod
    def _fields(item: BookIn, price: Decimal) -> dict:
        return {
            "title": item.title,
            "price": price,
            "availability": item.availability,
            "stock": item.stock,
            "rating": item.rating,
            "description": item.description,
            "image_url": item.image_url,
            "url": item.url,
        }
