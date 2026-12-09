"""Dependências injetadas nas rotas: sessão de banco e autenticação por API key."""
from __future__ import annotations

import secrets
from collections.abc import Iterator

from fastapi import Depends, Request
from fastapi.security import APIKeyHeader
from sqlalchemy.orm import Session

from .errors import Unauthorized

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False, description="Chave para operações de escrita.")


def get_session(request: Request) -> Iterator[Session]:
    session: Session = request.app.state.session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def require_api_key(request: Request, key: str | None = Depends(api_key_header)) -> None:
    expected: str = request.app.state.settings.api_key
    # compare_digest evita vazar o tamanho do prefixo correto por tempo de resposta.
    if not key or not secrets.compare_digest(key.encode(), expected.encode()):
        raise Unauthorized("API key ausente ou inválida (header X-API-Key).")
