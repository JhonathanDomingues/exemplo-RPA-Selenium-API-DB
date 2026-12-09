"""Fábrica da aplicação FastAPI."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import Settings, get_settings
from .db import make_engine, make_session_factory
from .errors import install_error_handlers
from .routers import books, health, ingest, runs, stats

DESCRIPTION = """
Catálogo de livros coletado por um robô RPA (Selenium) em
[books.toscrape.com](https://books.toscrape.com).

* **Escrita** (`/ingest`, `POST/PATCH /runs`) exige o header `X-API-Key`.
* **Leitura** é aberta.
* Erros seguem sempre o formato `{"error": {"code", "message", "details"}}`.
"""

TAGS = [
    {"name": "catálogo", "description": "Consulta de livros, categorias e indicadores."},
    {"name": "ingestão", "description": "Entrada de dados do robô (upsert idempotente)."},
    {"name": "execuções", "description": "Registro de cada execução (run) do robô."},
    {"name": "saúde", "description": "Liveness/readiness para orquestradores."},
]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = make_engine(settings.sqlalchemy_url, echo=settings.log_sql)

    app = FastAPI(
        title="Coletor RPA API",
        version="1.0.0",
        description=DESCRIPTION,
        openapi_tags=TAGS,
        license_info={"name": "MIT"},
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_list,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type", "X-API-Key"],
    )
    install_error_handlers(app)
    for r in (health.router, books.router, stats.router, ingest.router, runs.router):
        app.include_router(r)
    return app


app = create_app()
