"""Fixtures compartilhadas.

Por padrão os testes usam SQLite num arquivo temporário. Com `DATABASE_URL`
apontando para um Postgres (como no CI), a mesma suíte roda contra ele.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.config import Settings
from api.db import Base
from api.main import create_app

FIXTURES = Path(__file__).parent / "fixtures"
API_KEY = "test-key"


@pytest.fixture
def db_url(tmp_path) -> str:
    return os.environ.get("DATABASE_URL") or f"sqlite:///{tmp_path / 'test.db'}"


@pytest.fixture
def app(db_url):
    application = create_app(Settings(database_url=db_url, api_key=API_KEY, cors_origins="http://localhost:3000"))
    engine = application.state.engine
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield application
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def client(app) -> TestClient:
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth() -> dict:
    return {"X-API-Key": API_KEY}


def make_book(upc: str = "u1", **over) -> dict:
    data = {
        "upc": upc,
        "title": f"Livro {upc}",
        "price": "10.00",
        "availability": "In stock (5 available)",
        "stock": 5,
        "rating": 3,
        "category": "Travel",
        "description": "desc",
        "image_url": "https://books.toscrape.com/media/x.jpg",
        "url": f"https://books.toscrape.com/catalogue/{upc}/index.html",
    }
    data.update(over)
    return data


def fixture_html(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")
