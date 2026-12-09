"""Retry com backoff exponencial do cliente da API."""
import httpx
import pytest

from rpa.client import ApiClient, ApiError


def make_client(responses, sleeps):
    calls = []

    def handler(request: httpx.Request):
        calls.append(request)
        r = responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    client = ApiClient("http://api", "k", retries=3, backoff=0.1, transport=httpx.MockTransport(handler), sleep=sleeps.append)
    return client, calls


def test_repete_falhas_transitorias_com_backoff_exponencial():
    sleeps = []
    client, calls = make_client(
        [httpx.ConnectError("caiu"), httpx.Response(503), httpx.Response(200, json={"id": 7})], sleeps
    )
    assert client.create_run("x") == 7
    assert len(calls) == 3
    assert calls[0].headers["X-API-Key"] == "k"
    # 0.1 * 2^n + jitter em [0, 0.1)
    assert 0.1 <= sleeps[0] < 0.2 and 0.2 <= sleeps[1] < 0.3


def test_nao_repete_erro_definitivo():
    sleeps = []
    client, calls = make_client([httpx.Response(401, json={"error": {}})], sleeps)
    with pytest.raises(ApiError) as exc:
        client.update_run(1, status="success")
    assert exc.value.status == 401 and len(calls) == 1 and sleeps == []


def test_desiste_apos_esgotar_tentativas():
    sleeps = []
    client, calls = make_client([httpx.Response(500)] * 4, sleeps)
    with pytest.raises(ApiError, match="4 tentativas"):
        client.ingest([{"upc": "x"}], None)
    assert len(calls) == 4 and len(sleeps) == 3


def test_ingest_repete_conflito_409():
    sleeps = []
    client, calls = make_client([httpx.Response(409), httpx.Response(200, json={"new": 1})], sleeps)
    assert client.ingest([{"upc": "x"}], None) == {"new": 1}


def test_patch_nao_repete_409():
    client, calls = make_client([httpx.Response(409)], [])
    with pytest.raises(ApiError):
        client.update_run(1, status="failed")
    assert len(calls) == 1
