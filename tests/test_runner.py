"""Ciclo de vida dos jobs do runner HTTP, com o robô substituído por um executor falso."""
import logging
import threading
import time

import pytest
from fastapi.testclient import TestClient

from rpa.runner import LOG_LINES, create_runner_app

log = logging.getLogger("rpa.robot")


def wait_status(client, job_id, statuses, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = client.get(f"/jobs/{job_id}").json()
        if body["status"] in statuses:
            return body
        time.sleep(0.02)
    raise AssertionError(f"job não chegou a {statuses}: {body}")


@pytest.fixture
def gate():
    return {"release": threading.Event(), "started": threading.Event(), "calls": []}


@pytest.fixture
def runner(gate):
    def fake_job(max_pages, on_progress):
        gate["calls"].append(max_pages)
        gate["started"].set()
        log.info("coletando", extra={"max_pages": max_pages})
        on_progress(0.5, 10)
        assert gate["release"].wait(5)
        if max_pages == 99:
            raise RuntimeError("site fora do ar")
        for i in range(LOG_LINES + 50):
            log.info("linha %d", i)
        return 20

    with TestClient(create_runner_app(job_fn=fake_job)) as c:
        yield c


def test_health(runner):
    assert runner.get("/health").json() == {"status": "ok"}


def test_ciclo_completo_de_um_job(runner, gate):
    resp = runner.post("/jobs", json={"params": {"max_pages": 3}})
    assert resp.status_code == 202
    body = resp.json()
    assert body["status"] == "queued" and isinstance(body["job_id"], str)
    job_id = body["job_id"]

    assert gate["started"].wait(5)
    running = wait_status(runner, job_id, {"running"})
    assert running["progress"] == 0.5 and running["items_collected"] == 10
    assert running["started_at"] is not None and running["finished_at"] is None

    # Só um job por vez.
    busy = runner.post("/jobs", json={"params": {"max_pages": None}})
    assert busy.status_code == 409

    gate["release"].set()
    done = wait_status(runner, job_id, {"success", "failed"})
    assert set(done) == {"job_id", "status", "started_at", "finished_at", "items_collected", "progress", "logs", "error"}
    assert done["status"] == "success" and done["error"] is None
    assert done["progress"] == 1.0 and done["items_collected"] == 20
    assert done["finished_at"] is not None
    assert len(done["logs"]) == LOG_LINES  # só as últimas 200 linhas
    assert '"linha 249"' in done["logs"][-1]
    assert gate["calls"] == [3]

    # Liberado, aceita um novo job (e params é opcional).
    gate["release"].clear()
    gate["started"].clear()
    nxt = runner.post("/jobs", json={})
    assert nxt.status_code == 202
    gate["release"].set()
    wait_status(runner, nxt.json()["job_id"], {"success"})
    assert gate["calls"] == [3, None]


def test_job_com_falha(runner, gate):
    gate["release"].set()
    job_id = runner.post("/jobs", json={"params": {"max_pages": 99}}).json()["job_id"]
    done = wait_status(runner, job_id, {"success", "failed"})
    assert done["status"] == "failed"
    assert "site fora do ar" in done["error"]
    assert any("job falhou" in line for line in done["logs"])


def test_job_inexistente(runner):
    assert runner.get("/jobs/nao-existe").status_code == 404


def test_params_invalidos(runner):
    assert runner.post("/jobs", json={"params": {"max_pages": "muitas"}}).status_code == 422
    assert runner.post("/jobs", json={"params": {"max_pages": 0}}).status_code == 422
