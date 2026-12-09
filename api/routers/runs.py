from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from ..deps import get_session, require_api_key
from ..schemas import ErrorResponse, RunCreate, RunOut, RunPage, RunUpdate
from ..services.runs import RunService

router = APIRouter(prefix="/runs", tags=["execuções"])

_auth_errors = {401: {"model": ErrorResponse, "description": "API key ausente ou inválida"}}


@router.post(
    "",
    response_model=RunOut,
    status_code=status.HTTP_201_CREATED,
    summary="Abre uma execução do robô",
    dependencies=[Depends(require_api_key)],
    responses=_auth_errors,
)
def create_run(payload: RunCreate | None = None, session: Session = Depends(get_session)) -> RunOut:
    return RunService(session).create(payload or RunCreate())


@router.patch(
    "/{run_id}",
    response_model=RunOut,
    summary="Atualiza contadores ou finaliza uma execução",
    description="Com `status` = `success` ou `failed`, grava `finished_at`. Um run finalizado não muda de status.",
    dependencies=[Depends(require_api_key)],
    responses={
        **_auth_errors,
        404: {"model": ErrorResponse, "description": "Run inexistente"},
        409: {"model": ErrorResponse, "description": "Run já finalizado"},
    },
)
def update_run(run_id: int, payload: RunUpdate, session: Session = Depends(get_session)) -> RunOut:
    return RunService(session).update(run_id, payload)


@router.get("", response_model=RunPage, summary="Lista execuções (mais recentes primeiro)")
def list_runs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    session: Session = Depends(get_session),
) -> RunPage:
    return RunService(session).list(page, page_size)
