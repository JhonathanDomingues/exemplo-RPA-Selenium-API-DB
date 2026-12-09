"""Cliente HTTP da API com retry e backoff exponencial com jitter."""
from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable

import httpx

log = logging.getLogger("rpa.client")

RETRYABLE_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})


class ApiError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class ApiClient:
    """Fala com a API do coletor.

    Falhas transitórias (rede, 5xx, 429; e 409 de escrita concorrente na ingestão) são repetidas
    até `retries` vezes, esperando `backoff * 2**tentativa` (+ jitter) entre elas.
    Erros 4xx definitivos (401, 422...) não são repetidos: repetir não resolveria.
    """

    def __init__(
        self,
        base_url: str,
        api_key: str,
        retries: int = 5,
        backoff: float = 0.5,
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        http: httpx.Client | None = None,
    ):
        self.retries = retries
        self.backoff = backoff
        self.sleep = sleep
        headers = {"X-API-Key": api_key, "User-Agent": "coletor-rpa/1.0"}
        if http is not None:  # injeção para testes (ex.: TestClient da API)
            http.headers.update(headers)
            self.http = http
        else:
            self.http = httpx.Client(base_url=base_url, headers=headers, timeout=timeout, transport=transport)

    def close(self) -> None:
        self.http.close()

    def _delay(self, attempt: int) -> float:
        return self.backoff * (2**attempt) + random.uniform(0, self.backoff)

    def request(self, method: str, path: str, json: dict | None = None, extra_retry: frozenset = frozenset()) -> dict:
        retryable = RETRYABLE_STATUS | extra_retry
        last_error: str = ""
        for attempt in range(self.retries + 1):
            try:
                resp = self.http.request(method, path, json=json)
            except httpx.TransportError as exc:
                last_error = f"{type(exc).__name__}: {exc}"
            else:
                if resp.status_code < 400:
                    return resp.json() if resp.content else {}
                if resp.status_code not in retryable:
                    raise ApiError(f"{method} {path} -> {resp.status_code}: {resp.text[:300]}", resp.status_code)
                last_error = f"HTTP {resp.status_code}"
            if attempt < self.retries:
                delay = self._delay(attempt)
                log.warning(
                    "falha transitória na API; nova tentativa",
                    extra={"path": path, "attempt": attempt + 1, "delay_s": round(delay, 2), "reason": last_error},
                )
                self.sleep(delay)
        raise ApiError(f"{method} {path} falhou após {self.retries + 1} tentativas ({last_error})")

    # ---- operações de alto nível ----

    def create_run(self, source: str) -> int:
        return int(self.request("POST", "/runs", {"source": source})["id"])

    def update_run(self, run_id: int, **fields) -> dict:
        return self.request("PATCH", f"/runs/{run_id}", fields)

    def ingest(self, books: list[dict], run_id: int | None) -> dict:
        return self.request("POST", "/ingest/books", {"run_id": run_id, "books": books}, extra_retry=frozenset({409}))
