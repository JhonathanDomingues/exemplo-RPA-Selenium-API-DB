"""Modo runner: expõe o robô por HTTP para ser disparado por um orquestrador
(por exemplo, o projeto painel-robos).

Contrato (estável; outros projetos dependem dele):

- ``POST /jobs``  body ``{"params": {"max_pages": int|null}}`` -> 202 ``{"job_id", "status": "queued"}``;
  409 se já houver um job em andamento (no máximo 1 por vez).
- ``GET /jobs/{job_id}`` -> ``{"job_id", "status", "started_at", "finished_at",
  "items_collected", "progress", "logs", "error"}``.
- ``GET /health`` -> ``{"status": "ok"}``.
"""
from __future__ import annotations

import logging
import threading
import uuid
from collections import deque
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .config import RobotConfig
from .logs import JsonFormatter

JobStatus = Literal["queued", "running", "success", "failed"]
LOG_LINES = 200

# Assinatura do executor: (max_pages, on_progress(progress, items)) -> itens coletados.
JobFn = Callable[[int | None, Callable[[float, int], None]], int]


def default_job_fn(max_pages: int | None, on_progress: Callable[[float, int], None]) -> int:
    from .robot import Robot

    cfg = RobotConfig.from_env().with_overrides(max_pages=max_pages)
    return Robot(cfg, on_progress=on_progress).run().items_collected


class JobParams(BaseModel):
    max_pages: int | None = Field(default=None, ge=1, description="Limite de páginas de listagem; null = sem limite")


class JobRequest(BaseModel):
    params: JobParams = Field(default_factory=JobParams)


class JobCreated(BaseModel):
    job_id: str
    status: JobStatus


class JobState(BaseModel):
    job_id: str
    status: JobStatus
    started_at: datetime | None = None
    finished_at: datetime | None = None
    items_collected: int = 0
    progress: float = Field(default=0.0, ge=0, le=1)
    logs: list[str] = Field(default_factory=list)
    error: str | None = None


class _Job:
    def __init__(self, job_id: str, params: JobParams):
        self.id = job_id
        self.params = params
        self.status: JobStatus = "queued"
        self.started_at: datetime | None = None
        self.finished_at: datetime | None = None
        self.items_collected = 0
        self.progress = 0.0
        self.error: str | None = None
        self.logs: deque[str] = deque(maxlen=LOG_LINES)

    def snapshot(self) -> JobState:
        return JobState(
            job_id=self.id,
            status=self.status,
            started_at=self.started_at,
            finished_at=self.finished_at,
            items_collected=self.items_collected,
            progress=round(self.progress, 4),
            logs=list(self.logs),
            error=self.error,
        )


class _DequeHandler(logging.Handler):
    def __init__(self, sink: deque):
        super().__init__(level=logging.INFO)
        self.sink = sink
        self.setFormatter(JsonFormatter())

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.sink.append(self.format(record))
        except Exception:  # pragma: no cover - log nunca pode derrubar o job
            self.handleError(record)


class JobManager:
    """Guarda os jobs em memória e garante no máximo um em execução."""

    def __init__(self, job_fn: JobFn):
        self.job_fn = job_fn
        self.jobs: dict[str, _Job] = {}
        self.lock = threading.Lock()
        self.active: _Job | None = None

    def submit(self, params: JobParams) -> _Job:
        with self.lock:
            if self.active is not None:
                raise RuntimeError(self.active.id)
            job = _Job(uuid.uuid4().hex, params)
            self.jobs[job.id] = job
            self.active = job
        threading.Thread(target=self._execute, args=(job,), name=f"job-{job.id[:8]}", daemon=True).start()
        return job

    def _execute(self, job: _Job) -> None:
        rpa_logger = logging.getLogger("rpa")
        handler = _DequeHandler(job.logs)
        rpa_logger.addHandler(handler)
        job.status, job.started_at = "running", datetime.now(timezone.utc)

        def on_progress(progress: float, items: int) -> None:
            job.progress = max(job.progress, min(progress, 1.0))
            job.items_collected = items

        try:
            job.items_collected = self.job_fn(job.params.max_pages, on_progress)
            job.progress, job.status = 1.0, "success"
        except Exception as exc:
            job.error = f"{type(exc).__name__}: {exc}"[:2000]
            job.status = "failed"
            rpa_logger.error("job falhou", extra={"job_id": job.id, "error": job.error})
        finally:
            job.finished_at = datetime.now(timezone.utc)
            rpa_logger.removeHandler(handler)
            with self.lock:
                self.active = None


def create_runner_app(job_fn: JobFn = default_job_fn) -> FastAPI:
    logging.getLogger("rpa").setLevel(logging.INFO)
    manager = JobManager(job_fn)
    app = FastAPI(title="Coletor RPA - runner", version="1.0.0", description="Dispara o robô por HTTP (1 job por vez).")
    app.state.manager = manager

    @app.get("/health", tags=["saúde"])
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/jobs", status_code=202, response_model=JobCreated, tags=["jobs"], responses={409: {"description": "Já existe um job em andamento"}})
    def create_job(req: JobRequest | None = None):
        try:
            job = manager.submit((req or JobRequest()).params)
        except RuntimeError as busy:
            return JSONResponse(
                status_code=409, content={"detail": "Já existe um job em andamento.", "job_id": str(busy)}
            )
        return JobCreated(job_id=job.id, status="queued")

    @app.get("/jobs/{job_id}", response_model=JobState, tags=["jobs"])
    def get_job(job_id: str) -> JobState:
        job = manager.jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job não encontrado.")
        return job.snapshot()

    return app
