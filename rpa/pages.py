"""Page Objects do site. Cada classe sabe abrir sua página e esperar que ela
esteja pronta; a extração em si é delegada ao parser puro (`rpa/parser.py`).
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from . import parser

log = logging.getLogger("rpa.pages")


class ScreenRecorder:
    """Salva um screenshot por página visitada (modo RPA_RECORD_DIR), usado para montar o GIF do README."""

    def __init__(self, directory: str | None):
        self.dir = Path(directory) if directory else None
        self.seq = 0
        if self.dir:
            self.dir.mkdir(parents=True, exist_ok=True)

    @property
    def enabled(self) -> bool:
        return self.dir is not None

    def snap(self, driver: WebDriver, label: str) -> None:
        if not self.dir:
            return
        # A coleta usa page_load_strategy "eager"; para o screenshot, espera as imagens (até 5 s).
        try:
            WebDriverWait(driver, 5).until(lambda d: d.execute_script("return document.readyState") == "complete")
        except Exception:
            pass
        self.seq += 1
        slug = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:40]
        driver.save_screenshot(str(self.dir / f"{self.seq:04d}-{slug}.png"))


class BasePage:
    READY_CSS = "body"

    def __init__(self, driver: WebDriver, timeout: float = 20.0, recorder: ScreenRecorder | None = None):
        self.driver = driver
        self.timeout = timeout
        self.recorder = recorder or ScreenRecorder(None)

    def open(self, url: str):
        self.driver.get(url)
        self.wait_ready()
        return self

    def wait_ready(self) -> None:
        WebDriverWait(self.driver, self.timeout).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, self.READY_CSS))
        )

    @property
    def html(self) -> str:
        return self.driver.page_source

    @property
    def url(self) -> str:
        return self.driver.current_url

    def highlight(self, css: str) -> None:
        """Destaca os elementos lidos pelo robô (só quando gravando, para o GIF)."""
        if self.recorder.enabled:
            self.driver.execute_script(
                "document.querySelectorAll(arguments[0]).forEach(e => {"
                "e.style.outline='3px solid #e5484d'; e.style.outlineOffset='3px';"
                "e.style.background='rgba(229,72,77,.08)'});",
                css,
            )


class HomePage(BasePage):
    READY_CSS = "div.side_categories"

    def categories(self) -> list[parser.CategoryLink]:
        self.highlight("div.side_categories")
        self.recorder.snap(self.driver, "home")
        return parser.parse_categories(self.html, self.url)


class CategoryPage(BasePage):
    READY_CSS = "ol.row, div.alert"

    def listing(self) -> parser.ListingPage:
        page = parser.parse_listing(self.html, self.url)
        self.highlight("article.product_pod h3 a, ul.pager li.current")
        title = self.driver.title.split("|")[0].strip()
        self.recorder.snap(self.driver, f"categoria-{title}-p{page.current_page}")
        return page


class BookPage(BasePage):
    READY_CSS = "article.product_page table.table"

    def book(self) -> parser.Book:
        book = parser.parse_book(self.html, self.url)
        self.highlight("div.product_main h1, div.product_main .price_color, div.product_main .availability, table.table")
        self.recorder.snap(self.driver, f"livro-{book.title}")
        return book
