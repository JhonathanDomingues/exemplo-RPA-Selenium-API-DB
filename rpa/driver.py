"""Criação do WebDriver: Selenium Grid remoto (Docker) ou Chrome local."""
from __future__ import annotations

import logging

from selenium import webdriver
from selenium.webdriver.remote.webdriver import WebDriver

from .config import RobotConfig

log = logging.getLogger("rpa.driver")


def chrome_options(cfg: RobotConfig) -> webdriver.ChromeOptions:
    opts = webdriver.ChromeOptions()
    if cfg.headless:
        opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1280,900")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--lang=en-US")
    # Não espera imagens/fontes de terceiros para considerar a página carregada.
    opts.page_load_strategy = "eager"
    if cfg.chrome_binary:
        opts.binary_location = cfg.chrome_binary
    return opts


def build_driver(cfg: RobotConfig) -> WebDriver:
    opts = chrome_options(cfg)
    if cfg.selenium_url:
        log.info("conectando ao Selenium remoto", extra={"selenium_url": cfg.selenium_url})
        driver = webdriver.Remote(command_executor=cfg.selenium_url, options=opts)
    else:
        # Sem SELENIUM_URL, o Selenium Manager resolve (e baixa, se preciso) Chrome e chromedriver.
        log.info("iniciando Chrome local via Selenium Manager", extra={"headless": cfg.headless})
        driver = webdriver.Chrome(options=opts)
    driver.set_page_load_timeout(cfg.page_timeout * 2)
    return driver
