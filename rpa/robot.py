"""Orquestração da coleta: categorias -> páginas -> detalhe -> lotes para a API."""
from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from selenium.common.exceptions import TimeoutException

from .client import ApiClient
from .config import RobotConfig
from .driver import build_driver
from .pages import BookPage, CategoryPage, HomePage, ScreenRecorder
from .parser import Book, ParseError

log = logging.getLogger("rpa.robot")

ProgressCallback = Callable[[float, int], None]


class RobotError(RuntimeError):
    pass


@dataclass
class RunResult:
    run_id: int | None = None
    status: str = "running"
    items_collected: int = 0
    items_failed: int = 0
    items_new: int = 0
    items_updated: int = 0
    items_unchanged: int = 0
    pages_visited: int = 0
    error: str | None = None
    elapsed_s: float = 0.0
    _buffer: list[Book] = field(default_factory=list, repr=False)

    def counters(self) -> dict:
        return {"items_new": self.items_new, "items_updated": self.items_updated, "items_unchanged": self.items_unchanged}


class Robot:
    def __init__(
        self,
        cfg: RobotConfig,
        client: ApiClient | None = None,
        driver_factory: Callable = build_driver,
        on_progress: ProgressCallback | None = None,
    ):
        self.cfg = cfg
        self.client = client or ApiClient(cfg.api_url, cfg.api_key, cfg.http_retries, cfg.http_backoff)
        self.driver_factory = driver_factory
        self.on_progress = on_progress or (lambda p, n: None)
        self.recorder = ScreenRecorder(cfg.record_dir)

    # ---------- API ----------

    def _flush(self, r: RunResult) -> None:
        if not r._buffer:
            return
        payload = [b.to_payload() for b in r._buffer]
        resp = self.client.ingest(payload, r.run_id)
        r.items_new += resp["new"]
        r.items_updated += resp["updated"]
        r.items_unchanged += resp["unchanged"]
        log.info("lote enviado", extra={"run_id": r.run_id, "size": len(payload), **{k: resp[k] for k in ("new", "updated", "unchanged")}})
        r._buffer.clear()
        # Mantém os contadores do run atualizados durante a execução (visível em GET /runs).
        self.client.update_run(r.run_id, **r.counters())

    # ---------- coleta ----------

    def run(self) -> RunResult:
        t0 = time.monotonic()
        r = RunResult()
        r.run_id = self.client.create_run(source=self.cfg.base_url)
        log.info("run iniciado", extra={"run_id": r.run_id, "max_pages": self.cfg.max_pages, "batch_size": self.cfg.batch_size})
        try:
            driver = self.driver_factory(self.cfg)
            try:
                self._collect(driver, r)
            finally:
                driver.quit()
            self._flush(r)
            if r.items_collected == 0:
                raise RobotError("nenhum livro coletado")
        except Exception as exc:
            r.status, r.error, r.elapsed_s = "failed", f"{type(exc).__name__}: {exc}"[:2000], time.monotonic() - t0
            log.error("run falhou", extra={"run_id": r.run_id, "error": r.error}, exc_info=not isinstance(exc, RobotError))
            try:
                self.client.update_run(r.run_id, status="failed", error=r.error, **r.counters())
            except Exception:  # a API pode ser justamente o que caiu
                log.exception("não foi possível marcar o run como failed")
            raise RobotError(r.error) from exc

        r.status, r.elapsed_s = "success", time.monotonic() - t0
        self.client.update_run(r.run_id, status="success", **r.counters())
        self.on_progress(1.0, r.items_collected)
        log.info(
            "run concluído",
            extra={
                "run_id": r.run_id,
                "collected": r.items_collected,
                "failed": r.items_failed,
                "pages": r.pages_visited,
                **r.counters(),
                "elapsed_s": round(r.elapsed_s, 1),
            },
        )
        return r

    def _collect(self, driver, r: RunResult) -> None:
        cfg = self.cfg
        kw = {"timeout": cfg.page_timeout, "recorder": self.recorder}
        categories = HomePage(driver, **kw).open(cfg.base_url).categories()
        log.info("categorias encontradas", extra={"total": len(categories)})

        for ci, cat in enumerate(categories):
            page = CategoryPage(driver, **kw).open(cat.url)
            while True:
                listing = page.listing()
                log.info(
                    "página de listagem",
                    extra={"category": cat.name, "page": listing.current_page, "of": listing.total_pages, "books": len(listing.book_urls)},
                )
                for bi, url in enumerate(listing.book_urls):
                    self._collect_book(driver, url, r, kw)
                    self.on_progress(self._progress(ci, len(categories), listing, bi + 1, r.pages_visited), r.items_collected)
                r.pages_visited += 1
                if cfg.max_pages and r.pages_visited >= cfg.max_pages:
                    log.info("limite de páginas atingido", extra={"max_pages": cfg.max_pages})
                    return
                if not listing.next_url:
                    break
                page.open(listing.next_url)

    def _collect_book(self, driver, url: str, r: RunResult, kw: dict) -> None:
        try:
            book = BookPage(driver, **kw).open(url).book()
        except (ParseError, TimeoutException) as exc:
            # Um livro com problema não derruba a coleta inteira; fica registrado no log.
            r.items_failed += 1
            log.warning("falha ao extrair livro", extra={"url": url, "error": f"{type(exc).__name__}: {exc}"[:300]})
            return
        r._buffer.append(book)
        r.items_collected += 1
        log.debug("livro extraído", extra={"upc": book.upc, "title": book.title, "price": str(book.price)})
        if len(r._buffer) >= self.cfg.batch_size:
            self._flush(r)

    def _progress(self, ci: int, n_cats: int, listing, books_done: int, pages_done: int) -> float:
        page_frac = books_done / max(len(listing.book_urls), 1)
        if self.cfg.max_pages:
            return min((pages_done + page_frac) / self.cfg.max_pages, 0.99)
        cat_frac = (listing.current_page - 1 + page_frac) / max(listing.total_pages, 1)
        return min((ci + cat_frac) / max(n_cats, 1), 0.99)
