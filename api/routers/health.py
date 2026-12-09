from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..deps import get_session
from ..errors import ServiceUnavailable
from ..schemas import ErrorResponse, HealthOut

router = APIRouter(tags=["saúde"])


@router.get(
    "/health",
    response_model=HealthOut,
    summary="Verifica a API e a conexão com o banco",
    responses={503: {"model": ErrorResponse, "description": "Banco indisponível"}},
)
def health(session: Session = Depends(get_session)) -> HealthOut:
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise ServiceUnavailable("Banco de dados indisponível.") from exc
    return HealthOut(status="ok", database="ok")
