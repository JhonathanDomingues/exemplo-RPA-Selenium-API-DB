from tests.conftest import make_book


def ingest(client, auth, books, run_id=None):
    resp = client.post("/ingest/books", json={"run_id": run_id, "books": books}, headers=auth)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_ingestao_e_idempotente(client, auth):
    lote = [make_book("a"), make_book("b"), make_book("c")]
    assert ingest(client, auth, lote) == {"received": 3, "new": 3, "updated": 0, "unchanged": 0}
    # Rodar de novo não duplica: tudo vira "unchanged".
    assert ingest(client, auth, lote) == {"received": 3, "new": 0, "updated": 0, "unchanged": 3}
    assert client.get("/books").json()["total"] == 3
    hist = client.get("/books/a").json()["price_history"]
    assert len(hist) == 1


def test_classifica_updated_e_unchanged(client, auth):
    ingest(client, auth, [make_book("a"), make_book("b")])
    res = ingest(client, auth, [make_book("a", stock=2, availability="In stock (2 available)"), make_book("b")])
    assert res == {"received": 2, "new": 0, "updated": 1, "unchanged": 1}
    assert client.get("/books/a").json()["stock"] == 2


def test_price_history_so_quando_o_preco_muda(client, auth):
    ingest(client, auth, [make_book("a", price="10.00")])
    res = ingest(client, auth, [make_book("a", price="10.00", description="nova descrição")])  # muda, mas não o preço
    assert res["updated"] == 1
    assert client.get("/books/a").json()["description"] == "nova descrição"
    ingest(client, auth, [make_book("a", price="12.50")])
    ingest(client, auth, [make_book("a", price="12.5")])  # mesmo preço com outra grafia
    ingest(client, auth, [make_book("a", price="9.99")])
    body = client.get("/books/a").json()
    assert [p["price"] for p in body["price_history"]] == [10.0, 12.5, 9.99]
    assert body["price"] == 9.99


def test_upc_repetido_no_mesmo_lote_vale_o_ultimo(client, auth):
    res = ingest(client, auth, [make_book("a", price="1.00"), make_book("a", price="2.00")])
    assert res["new"] == 1 and res["received"] == 2
    assert client.get("/books/a").json()["price"] == 2.0


def test_historico_associado_ao_run(client, auth):
    run_id = client.post("/runs", json={"source": "teste"}, headers=auth).json()["id"]
    ingest(client, auth, [make_book("a")], run_id=run_id)
    assert client.get("/books/a").json()["price_history"][0]["run_id"] == run_id


def test_run_inexistente_retorna_404_padronizado(client, auth):
    resp = client.post("/ingest/books", json={"run_id": 999, "books": [make_book()]}, headers=auth)
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


def test_validacao_retorna_erro_padronizado(client, auth):
    resp = client.post("/ingest/books", json={"books": [make_book(rating=7)]}, headers=auth)
    assert resp.status_code == 422
    err = resp.json()["error"]
    assert err["code"] == "validation_error"
    assert any("rating" in d["loc"] for d in err["details"])


def test_lote_vazio_e_rejeitado(client, auth):
    assert client.post("/ingest/books", json={"books": []}, headers=auth).status_code == 422


def test_categoria_nova_e_criada(client, auth):
    ingest(client, auth, [make_book("a", category="Poetry"), make_book("b", category="Poetry")])
    cats = client.get("/categories").json()
    assert cats == [{"name": "Poetry", "total_books": 2, "avg_price": 10.0}]
