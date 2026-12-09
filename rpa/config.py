"""Configuração do robô, lida de variáveis de ambiente."""
from __future__ import annotations

import os
from dataclasses import dataclass, replace


def _bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "sim", "on"}


def _int_or_none(value: str | None) -> int | None:
    if value is None or value.strip() == "" or value.strip() == "0":
        return None
    return int(value)


@dataclass(frozen=True)
class RobotConfig:
    base_url: str = "https://books.toscrape.com/"
    api_url: str = "http://localhost:8000"
    api_key: str = "dev-key"
    selenium_url: str | None = None
    max_pages: int | None = None  # páginas de listagem no total; None = sem limite
    batch_size: int = 50
    headless: bool = True
    record_dir: str | None = None
    page_timeout: float = 20.0
    http_retries: int = 5
    http_backoff: float = 0.5
    chrome_binary: str | None = None

    @classmethod
    def from_env(cls) -> RobotConfig:
        env = os.environ
        return cls(
            base_url=env.get("BASE_URL") or cls.base_url,
            api_url=(env.get("API_URL") or cls.api_url).rstrip("/"),
            api_key=env.get("API_KEY") or cls.api_key,
            selenium_url=env.get("SELENIUM_URL") or None,
            max_pages=_int_or_none(env.get("MAX_PAGES")),
            batch_size=int(env.get("BATCH_SIZE") or cls.batch_size),
            headless=_bool(env.get("HEADLESS"), True),
            record_dir=env.get("RPA_RECORD_DIR") or None,
            page_timeout=float(env.get("PAGE_TIMEOUT") or cls.page_timeout),
            http_retries=int(env.get("HTTP_RETRIES") or cls.http_retries),
            http_backoff=float(env.get("HTTP_BACKOFF") or cls.http_backoff),
            chrome_binary=env.get("CHROME_BINARY") or None,
        )

    def with_overrides(self, **changes) -> RobotConfig:
        return replace(self, **{k: v for k, v in changes.items() if v is not None})
