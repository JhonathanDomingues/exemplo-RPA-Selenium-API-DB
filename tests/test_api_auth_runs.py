import pytest

from tests.conftest import make_book


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "errada"}])
@pytest.mark.parametrize(
    "method,path,body",
    [
        ("post", "/ingest/books", {"books": [make_book()]}),
        ("post", "/runs", {"source": "x"}),
        ("patch", "/runs/1", {"status": "success"}),
    ],
)
def test_escrita_exige_api_key(client, headers, method, path, body):
    resp = getattr(client, method)(path, json=body, headers=headers)
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"


def test_leitura_e_aberta(client):
    for path in ("/books", "/categories", "/stats", "/runs", "/health"):
        assert client.get(path).status_code == 200, path


def test_ciclo_de_vida_do_run(client, auth):
    run = client.post("/runs", json={"source": "books.toscrape.com"}, headers=auth).json()
    assert run["status"] == "running" and run["finished_at"] is None

    mid = client.patch(f"/runs/{run['id']}", json={"items_new": 5}, headers=auth).json()
    assert mid["items_new"] == 5 and mid["status"] == "running"

    done = client.patch(
        f"/runs/{run['id']}", json={"status": "success", "items_new": 10, "items_unchanged": 2}, headers=auth
    ).json()
    assert done["status"] == "success"
    assert done["finished_at"] is not None
    assert (done["items_new"], done["items_updated"], done["items_unchanged"]) == (10, 0, 2)

    # Um run finalizado não volta a mudar de status.
    resp = client.patch(f"/runs/{run['id']}", json={"status": "failed"}, headers=auth)
    assert resp.status_code == 409


def test_run_com_falha_guarda_erro(client, auth):
    rid = client.post("/runs", headers=auth).json()["id"]
    body = client.patch(f"/runs/{rid}", json={"status": "failed", "error": "TimeoutException"}, headers=auth).json()
    assert body["status"] == "failed" and body["error"] == "TimeoutException"


def test_patch_run_inexistente(client, auth):
    assert client.patch("/runs/42", json={"status": "success"}, headers=auth).status_code == 404


def test_status_invalido(client, auth):
    rid = client.post("/runs", headers=auth).json()["id"]
    assert client.patch(f"/runs/{rid}", json={"status": "talvez"}, headers=auth).status_code == 422


def test_lista_runs_mais_recente_primeiro(client, auth):
    ids = [client.post("/runs", headers=auth).json()["id"] for _ in range(3)]
    body = client.get("/runs?page_size=2").json()
    assert body["total"] == 3
    assert [r["id"] for r in body["items"]] == ids[::-1][:2]


def test_cors_configuravel(client):
    resp = client.options(
        "/books",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_health_checa_banco(client):
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}


def test_openapi_documentado(client):
    spec = client.get("/openapi.json").json()
    tags = {t["name"] for t in spec["tags"]}
    assert {"catálogo", "ingestão", "execuções", "saúde"} <= tags
    assert "X-API-Key" in str(spec["components"]["securitySchemes"])
