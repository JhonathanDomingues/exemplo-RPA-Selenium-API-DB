"""Parser do HTML de books.toscrape.com.

Funções puras: recebem HTML (str) e a URL da página e devolvem dados tipados.
Não dependem de navegador, então são testadas com páginas reais salvas em
`tests/fixtures/`. A navegação (Selenium) fica em `rpa/pages.py`.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from urllib.parse import urljoin

from bs4 import BeautifulSoup

RATING_WORDS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
_STOCK_RE = re.compile(r"\((\d+)\s+available\)", re.IGNORECASE)
_PAGE_RE = re.compile(r"Page\s+(\d+)\s+of\s+(\d+)", re.IGNORECASE)


class ParseError(ValueError):
    """O HTML não tem a estrutura esperada (layout mudou ou página errada)."""


@dataclass(frozen=True)
class CategoryLink:
    name: str
    url: str


@dataclass(frozen=True)
class ListingPage:
    book_urls: list[str]
    next_url: str | None
    current_page: int
    total_pages: int
    total_results: int | None


@dataclass(frozen=True)
class Book:
    upc: str
    title: str
    price: Decimal
    availability: str
    stock: int
    rating: int
    category: str
    description: str | None
    image_url: str | None
    url: str

    def to_payload(self) -> dict:
        data = asdict(self)
        data["price"] = str(self.price)
        return data


# ---------- conversões ----------


def parse_price(text: str) -> Decimal:
    """'£51.77' -> Decimal('51.77'). Aceita também 'Â£51.77' (mojibake comum de encoding)."""
    cleaned = re.sub(r"[^\d.,]", "", text or "").replace(",", "")
    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ParseError(f"preço inválido: {text!r}") from exc
    return value.quantize(Decimal("0.01"))


def parse_stock(text: str) -> int:
    """'In stock (19 available)' -> 19; 'In stock' sem número -> 1; 'Out of stock' -> 0."""
    text = " ".join((text or "").split())
    if m := _STOCK_RE.search(text):
        return int(m.group(1))
    if text.lower().startswith("in stock"):
        return 1
    return 0


def parse_rating(classes: list[str] | str) -> int:
    """['star-rating', 'Three'] -> 3."""
    if isinstance(classes, str):
        classes = classes.split()
    for c in classes:
        if c in RATING_WORDS:
            return RATING_WORDS[c]
    raise ParseError(f"nota não encontrada em {classes!r}")


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def _text(node) -> str:
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


# ---------- páginas ----------


def parse_categories(html: str, page_url: str) -> list[CategoryLink]:
    """Lista de categorias da barra lateral (exclui o nó raiz 'Books')."""
    soup = _soup(html)
    links = soup.select("div.side_categories ul.nav-list > li > ul > li > a")
    if not links:
        raise ParseError("barra de categorias não encontrada")
    return [CategoryLink(name=_text(a), url=urljoin(page_url, a["href"])) for a in links]


def parse_listing(html: str, page_url: str) -> ListingPage:
    """Página de listagem (categoria ou catálogo): links dos livros e paginação."""
    soup = _soup(html)
    pods = soup.select("article.product_pod h3 a[href]")
    book_urls = [urljoin(page_url, a["href"]) for a in pods]

    nxt = soup.select_one("ul.pager li.next a[href]")
    current, total = 1, 1
    if m := _PAGE_RE.search(_text(soup.select_one("ul.pager li.current"))):
        current, total = int(m.group(1)), int(m.group(2))

    total_results = None
    form = soup.select_one("form.form-horizontal strong")
    if form and form.get_text(strip=True).isdigit():
        total_results = int(form.get_text(strip=True))

    return ListingPage(
        book_urls=book_urls,
        next_url=urljoin(page_url, nxt["href"]) if nxt else None,
        current_page=current,
        total_pages=total,
        total_results=total_results,
    )


def parse_book(html: str, page_url: str) -> Book:
    """Página de detalhe de um livro."""
    soup = _soup(html)
    main = soup.select_one("article.product_page")
    if main is None:
        raise ParseError(f"página de detalhe não reconhecida: {page_url}")

    info = {_text(tr.th): _text(tr.td) for tr in main.select("table.table tr") if tr.th and tr.td}
    upc = info.get("UPC")
    if not upc:
        raise ParseError(f"UPC ausente em {page_url}")

    title = _text(main.select_one("div.product_main h1"))
    price = parse_price(_text(main.select_one("div.product_main p.price_color")))
    availability = info.get("Availability") or _text(main.select_one("div.product_main p.availability"))
    rating_node = main.select_one("div.product_main p.star-rating")
    rating = parse_rating(rating_node.get("class", []) if rating_node else [])

    crumbs = soup.select("ul.breadcrumb li a")
    # Home > Books > <Categoria> > (livro ativo)
    category = _text(crumbs[-1]) if len(crumbs) >= 3 else "Default"

    desc_anchor = main.select_one("#product_description")
    desc_node = desc_anchor.find_next_sibling("p") if desc_anchor else None
    description = desc_node.get_text(strip=True) if desc_node else None

    img = main.select_one("#product_gallery img[src]")
    image_url = urljoin(page_url, img["src"]) if img else None

    return Book(
        upc=upc,
        title=title,
        price=price,
        availability=availability,
        stock=parse_stock(availability),
        rating=rating,
        category=category,
        description=description or None,
        image_url=image_url,
        url=page_url,
    )
