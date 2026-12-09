"""Robô de ponta a ponta sem navegador: um WebDriver falso serve as páginas reais
salvas em fixtures, e os lotes vão para a API de verdade (SQLite, TestClient).
"""
import hashlib
import re

import pytest
from bs4 import BeautifulSoup
from selenium.common.exceptions import NoSuchElementException

from rpa.client import ApiClient
from rpa.config import RobotConfig
from rpa.robot import Robot, RobotError
from tests.conftest import API_KEY, fixture_html

BASE = "https://books.toscrape.com/"


class FakeDriver:
    """Implementa só o que os Page Objects usam: get, page_source, current_url, title, find_element."""

    def __init__(self):
        self.visited: list[str] = []
        self.current_url = ""
        self.page_source = ""
        self.quit_called = False
        self.detail = fixture_html("livro_detalhe.html")

    def get(self, url):
        self.visited.append(url)
        self.current_url = url
        if url == BASE:
            self.page_source = fixture_html("home.html")
        elif url.endswith("travel_2/index.html"):
            self.page_source = fixture_html("categoria_travel_page1.html")
        elif url.endswith("mystery_3/index.html"):
            self.page_source = fixture_html("categoria_mystery_page1.html")
        elif re.search(r"catalogue/[^/]+_\d+/index.html$", url):
            # Gera um detalhe distinto por livro, a partir do HTML real.
            upc = hashlib.md5(url.encode()).hexdigest()[:16]
            slug = url.split("/")[-2]
            self.page_source = self.detail.replace("a22124811bfa8350", upc).replace(
                "<h1>It&#39;s Only the Himalayas</h1>", f"<h1>{slug}</h1>"
            )
        else:
            self.page_source = "<html><body>404</body></html>"

    @property
    def title(self):
        t = BeautifulSoup(self.page_source, "html.parser").title
        return t.get_text(strip=True) if t else ""

    def find_element(self, by, value):
        if BeautifulSoup(self.page_source, "html.parser").select_one(value) is None:
            raise NoSuchElementException(value)
        return object()

    def execute_script(self, script, *args):
        return "complete" if "readyState" in script else None

    def save_screenshot(self, path):
        open(path, "wb").write(b"png")
        return True

    def quit(self):
        self.quit_called = True


@pytest.fixture
def api_client(client):
    return ApiClient("http://testserver", API_KEY, retries=0, http=client)


def test_coleta_paginas_envia_lotes_e_fecha_o_run(client, api_client, tmp_path):
    driver = FakeDriver()
    progress = []
    cfg = RobotConfig(base_url=BASE, max_pages=2, batch_size=7, record_dir=str(tmp_path / "frames"))
    robot = Robot(cfg, client=api_client, driver_factory=lambda c: driver, on_progress=lambda p, n: progress.append((p, n)))

    result = robot.run()

    # Travel (11 livros, 1 página) + Mystery página 1 (20 livros) = 2 páginas, 31 livros.
    assert result.status == "success"
    assert result.items_collected == 31 and result.items_new == 31 and result.pages_visited == 2
    assert driver.quit_called
    assert progress[-1] == (1.0, 31)
    assert all(0 <= p <= 1 for p, _ in progress)
    assert len(list((tmp_path / "frames").glob("*.png"))) == 1 + 2 + 31  # home + listagens + detalhes

    stats = client.get("/stats").json()
    assert stats["total_books"] == 31
    run = stats["last_run"]
    assert (run["status"], run["items_new"], run["finished_at"] is not None) == ("success", 31, True)

    # Segunda execução: nada novo, tudo "unchanged" (idempotência ponta a ponta).
    again = Robot(cfg.with_overrides(record_dir=None), client=api_client, driver_factory=lambda c: FakeDriver()).run()
    assert (again.items_new, again.items_unchanged) == (0, 31)
    assert client.get("/stats").json()["total_books"] == 31


def test_falha_marca_run_como_failed(client, api_client):
    def broken_driver(cfg):
        raise RuntimeError("selenium fora do ar")

    with pytest.raises(RobotError, match="selenium fora do ar"):
        Robot(RobotConfig(base_url=BASE), client=api_client, driver_factory=broken_driver).run()

    run = client.get("/runs").json()["items"][0]
    assert run["status"] == "failed"
    assert "selenium fora do ar" in run["error"]


def test_livro_com_erro_nao_derruba_a_coleta(client, api_client):
    driver = FakeDriver()
    driver.detail = driver.detail.replace('<th>UPC</th>', '<th>XXX</th>', 1)  # quebra o UPC de todos os detalhes
    with pytest.raises(RobotError, match="nenhum livro coletado"):
        Robot(RobotConfig(base_url=BASE, max_pages=1), client=api_client, driver_factory=lambda c: driver).run()
    assert client.get("/runs").json()["items"][0]["status"] == "failed"


def test_config_de_env(monkeypatch):
    monkeypatch.setenv("API_URL", "http://api:8000/")
    monkeypatch.setenv("SELENIUM_URL", "")
    monkeypatch.setenv("MAX_PAGES", "3")
    monkeypatch.setenv("BATCH_SIZE", "10")
    monkeypatch.setenv("HEADLESS", "false")
    cfg = RobotConfig.from_env()
    assert (cfg.api_url, cfg.selenium_url, cfg.max_pages, cfg.batch_size, cfg.headless) == ("http://api:8000", None, 3, 10, False)
    monkeypatch.setenv("MAX_PAGES", "0")
    assert RobotConfig.from_env().max_pages is None
