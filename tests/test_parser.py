"""Parser testado sobre páginas reais salvas de books.toscrape.com (tests/fixtures)."""
from decimal import Decimal

import pytest

from rpa.parser import ParseError, parse_book, parse_categories, parse_listing, parse_price, parse_rating, parse_stock
from tests.conftest import fixture_html

BASE = "https://books.toscrape.com/"
DETAIL_URL = BASE + "catalogue/its-only-the-himalayas_981/index.html"
MYSTERY_URL = BASE + "catalogue/category/books/mystery_3/index.html"
TRAVEL_URL = BASE + "catalogue/category/books/travel_2/index.html"


def test_detalhe_do_livro():
    book = parse_book(fixture_html("livro_detalhe.html"), DETAIL_URL)
    assert book.upc == "a22124811bfa8350"
    assert book.title == "It's Only the Himalayas"
    assert book.price == Decimal("45.17") and isinstance(book.price, Decimal)
    assert book.stock == 19
    assert book.availability == "In stock (19 available)"
    assert book.rating == 2
    assert book.category == "Travel"
    assert book.description.startswith("“Wherever you go")
    assert book.image_url == BASE + "media/cache/6d/41/6d418a73cc7d4ecfd75ca11d854041db.jpg"
    assert book.url == DETAIL_URL


def test_payload_serializa_preco_como_string():
    payload = parse_book(fixture_html("livro_detalhe.html"), DETAIL_URL).to_payload()
    assert payload["price"] == "45.17"
    assert set(payload) >= {"upc", "title", "price", "stock", "rating", "category", "description", "image_url", "url"}


def test_listagem_com_paginacao():
    page = parse_listing(fixture_html("categoria_mystery_page1.html"), MYSTERY_URL)
    assert len(page.book_urls) == 20
    assert page.book_urls[0] == BASE + "catalogue/sharp-objects_997/index.html"
    assert page.next_url == BASE + "catalogue/category/books/mystery_3/page-2.html"
    assert (page.current_page, page.total_pages, page.total_results) == (1, 2, 32)


def test_listagem_de_pagina_unica():
    page = parse_listing(fixture_html("categoria_travel_page1.html"), TRAVEL_URL)
    assert len(page.book_urls) == 11
    assert page.next_url is None
    assert (page.current_page, page.total_pages) == (1, 1)


def test_categorias_da_home():
    cats = parse_categories(fixture_html("home.html"), BASE + "index.html")
    assert len(cats) == 50
    assert cats[0].name == "Travel" and cats[0].url == TRAVEL_URL
    assert "Books" not in {c.name for c in cats}


@pytest.mark.parametrize("text,expected", [("£51.77", "51.77"), ("Â£13.99", "13.99"), ("£1,024.5", "1024.50")])
def test_preco(text, expected):
    assert parse_price(text) == Decimal(expected)


def test_preco_invalido():
    with pytest.raises(ParseError):
        parse_price("grátis")


@pytest.mark.parametrize(
    "text,expected",
    [("In stock (19 available)", 19), ("  In stock\n (1 available) ", 1), ("In stock", 1), ("Out of stock", 0), ("", 0)],
)
def test_estoque(text, expected):
    assert parse_stock(text) == expected


@pytest.mark.parametrize("classes,expected", [(["star-rating", "One"], 1), ("star-rating Five", 5)])
def test_nota(classes, expected):
    assert parse_rating(classes) == expected


def test_nota_ausente():
    with pytest.raises(ParseError):
        parse_rating(["star-rating"])


def test_pagina_errada_gera_parse_error():
    with pytest.raises(ParseError):
        parse_book(fixture_html("categoria_travel_page1.html"), TRAVEL_URL)
