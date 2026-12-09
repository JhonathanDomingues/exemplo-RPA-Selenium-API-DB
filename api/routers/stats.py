from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..deps import get_session
from ..schemas import Stats
from ..services.stats import StatsService

router = APIRouter(tags=["catálogo"])


@router.get(
    "/stats",
    response_model=Stats,
    summary="Indicadores do catálogo",
    description="Totais, faixa e média de preço, distribuição de notas, top 5 categorias e o último run.",
)
def stats(session: Session = Depends(get_session)) -> Stats:
    return StatsService(session).compute()
