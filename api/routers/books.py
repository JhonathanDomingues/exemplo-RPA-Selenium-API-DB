from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..deps import get_session
from ..repositories.books import BookFilters
from ..schemas import BookDetail, BookPage, CategoryOut, ErrorResponse
from ..services.books import BookService

router = APIRouter(tags=["catálogo"])


@router.get("/books", response_model=BookPage, summary="Busca livros com filtros e paginação")
def list_books(
    categoria: str | None = Query(None, description="Nome da categoria (sem diferenciar maiúsculas)", examples=["Travel"]),
    preco_min: Decimal | None = Query(None, ge=0, examples=["10.00"]),
    preco_max: Decimal | None = Query(None, ge=0, examples=["30.00"]),
    nota_min: int | None = Query(None, ge=1, le=5, description="Nota mínima (1 a 5)"),
    em_estoque: bool | None = Query(None, description="true: só com estoque; false: só esgotados"),
    busca: str | None = Query(None, min_length=2, max_length=100, description="Trecho do título"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    session: Session = Depends(get_session),
) -> BookPage:
    filters = BookFilters(categoria, preco_min, preco_max, nota_min, em_estoque, busca)
    return BookService(session).search(filters, page, page_size)


@router.get(
    "/books/{upc}",
    response_model=BookDetail,
    summary="Detalhe de um livro, com histórico de preço",
    responses={404: {"model": ErrorResponse, "description": "UPC inexistente"}},
)
def get_book(upc: str, session: Session = Depends(get_session)) -> BookDetail:
    return BookService(session).detail(upc)


@router.get("/categories", response_model=list[CategoryOut], summary="Categorias com contagem e preço médio")
def list_categories(session: Session = Depends(get_session)) -> list[CategoryOut]:
    return BookService(session).categories_with_stats()
