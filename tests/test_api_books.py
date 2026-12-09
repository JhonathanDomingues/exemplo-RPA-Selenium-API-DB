import pytest

from tests.conftest import make_book


@pytest.fixture
def catalogo(client, auth):
    books = [
        make_book("t1", title="Travel Light", category="Travel", price="10.00", rating=5, stock=3),
        make_book("t2", title="Heavy Travel", category="Travel", price="20.00", rating=2, stock=0, availability="Out of stock"),
        make_book("m1", title="Murder 100%", category="Mystery", price="30.00", rating=4, stock=1),
        make_book("m2", title="The Mystery", category="Mystery", price="40.00", rating=1, stock=7),
        make_book("p1", title="Poems", category="Poetry", price="50.00", rating=3, stock=2),
    ]
    assert client.post("/ingest/books", json={"books": books}, headers=auth).status_code == 200


def upcs(resp):
    assert resp.status_code == 200, resp.text
    return sorted(b["upc"] for b in resp.json()["items"])


@pytest.mark.usefixtures("catalogo")
class TestFiltros:
    def test_categoria_sem_diferenciar_maiusculas(self, client):
        assert upcs(client.get("/books?categoria=travel")) == ["t1", "t2"]

    def test_faixa_de_preco(self, client):
        assert upcs(client.get("/books?preco_min=20&preco_max=40")) == ["m1", "m2", "t2"]

    def test_nota_minima(self, client):
        assert upcs(client.get("/books?nota_min=4")) == ["m1", "t1"]

    def test_em_estoque(self, client):
        assert upcs(client.get("/books?em_estoque=true")) == ["m1", "m2", "p1", "t1"]
        assert upcs(client.get("/books?em_estoque=false")) == ["t2"]

    def test_busca_no_titulo(self, client):
        assert upcs(client.get("/books?busca=TRAVEL")) == ["t1", "t2"]

    def test_busca_escapa_curingas(self, client):
        assert upcs(client.get("/books?busca=100%25")) == ["m1"]

    def test_filtros_combinados(self, client):
        assert upcs(client.get("/books?categoria=Mystery&nota_min=2&em_estoque=true")) == ["m1"]

    def test_nota_fora_da_faixa(self, client):
        assert client.get("/books?nota_min=9").status_code == 422


@pytest.mark.usefixtures("catalogo")
def test_paginacao(client):
    p1 = client.get("/books?page=1&page_size=2").json()
    p3 = client.get("/books?page=3&page_size=2").json()
    assert (p1["total"], p1["pages"], len(p1["items"])) == (5, 3, 2)
    assert len(p3["items"]) == 1
    todos = [b["upc"] for p in (1, 2, 3) for b in client.get(f"/books?page={p}&page_size=2").json()["items"]]
    assert len(set(todos)) == 5  # sem repetição entre páginas (ordenação estável)
    assert client.get("/books?page_size=500").status_code == 422


@pytest.mark.usefixtures("catalogo")
def test_detalhe_e_404(client):
    body = client.get("/books/m1").json()
    assert body["title"] == "Murder 100%" and body["category"] == "Mystery"
    assert body["price_history"][0]["price"] == 30.0
    resp = client.get("/books/nao-existe")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


@pytest.mark.usefixtures("catalogo")
def test_categorias_com_contagem_e_media(client):
    cats = {c["name"]: c for c in client.get("/categories").json()}
    assert cats["Travel"] == {"name": "Travel", "total_books": 2, "avg_price": 15.0}
    assert cats["Mystery"]["avg_price"] == 35.0
