from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Run


class RunRepository:
    def __init__(self, session: Session):
        self.s = session

    def add(self, run: Run) -> Run:
        self.s.add(run)
        self.s.flush()
        return run

    def get(self, run_id: int) -> Run | None:
        return self.s.get(Run, run_id)

    def list(self, offset: int, limit: int) -> tuple[list[Run], int]:
        total = self.s.scalar(select(func.count(Run.id))) or 0
        rows = self.s.scalars(select(Run).order_by(Run.id.desc()).offset(offset).limit(limit))
        return list(rows), total

    def last(self) -> Run | None:
        return self.s.scalars(select(Run).order_by(Run.id.desc()).limit(1)).first()
