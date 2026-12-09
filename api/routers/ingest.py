from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..deps import get_session, require_api_key
from ..schemas import ErrorResponse, IngestRequest, IngestResult
from ..services.ingest import IngestService

router = APIRouter(prefix="/ingest", tags=["ingestão"])


@router.post(
    "/books",
    response_model=IngestResult,
    summary="Recebe um lote de livros (upsert idempotente por UPC)",
    description=(
        "Insere livros novos, atualiza os que mudaram e ignora os idênticos, comparando um hash "
        "SHA-256 do conteúdo. Reenviar o mesmo lote não duplica registros. Uma nova linha em "
        "`price_history` é criada apenas quando o preço muda."
    ),
    dependencies=[Depends(require_api_key)],
    responses={
        401: {"model": ErrorResponse, "description": "API key ausente ou inválida"},
        404: {"model": ErrorResponse, "description": "run_id inexistente"},
        409: {"model": ErrorResponse, "description": "Conflito de escrita concorrente"},
        422: {"model": ErrorResponse, "description": "Payload inválido"},
    },
)
def ingest_books(payload: IngestRequest, session: Session = Depends(get_session)) -> IngestResult:
    return IngestService(session).ingest(payload)
