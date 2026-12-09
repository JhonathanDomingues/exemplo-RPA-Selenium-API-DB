from __future__ import annotations

from sqlalchemy.orm import Session

from ..errors import Conflict, NotFound
from ..models import Run, utcnow
from ..repositories.runs import RunRepository
from ..schemas import RunCreate, RunOut, RunPage, RunUpdate


class RunService:
    def __init__(self, session: Session):
        self.repo = RunRepository(session)

    def create(self, data: RunCreate) -> RunOut:
        run = self.repo.add(Run(source=data.source, status="running", started_at=utcnow()))
        return RunOut.model_validate(run)

    def update(self, run_id: int, data: RunUpdate) -> RunOut:
        run = self.repo.get(run_id)
        if run is None:
            raise NotFound(f"Run {run_id} não encontrado.")
        if run.status != "running" and data.status is not None and data.status != run.status:
            raise Conflict(f"Run {run_id} já foi finalizado com status '{run.status}'.")
        changes = data.model_dump(exclude_unset=True)
        for field, value in changes.items():
            setattr(run, field, value)
        if data.status in ("success", "failed") and run.finished_at is None:
            run.finished_at = utcnow()
        return RunOut.model_validate(run)

    def list(self, page: int, page_size: int) -> RunPage:
        rows, total = self.repo.list((page - 1) * page_size, page_size)
        return RunPage(items=[RunOut.model_validate(r) for r in rows], total=total)
