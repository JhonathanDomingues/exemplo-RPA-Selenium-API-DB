from tests.conftest import make_book


def test_stats_vazio(client):
    body = client.get("/stats").json()
    assert body["total_books"] == 0
    assert body["avg_price"] is None
    assert body["rating_distribution"] == {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0}
    assert body["top_categories"] == [] and body["last_run"] is None


def test_stats_com_dados(client, auth):
    books = [make_book(f"c{i}", category=f"Cat{i % 6}", rating=(i % 5) + 1, price=f"{10 + i}.00") for i in range(12)]
    books.append(make_book("zero", category="Cat0", stock=0, availability="Out of stock", price="5.00"))
    rid = client.post("/runs", headers=auth).json()["id"]
    client.post("/ingest/books", json={"run_id": rid, "books": books}, headers=auth)
    client.patch(f"/runs/{rid}", json={"status": "success", "items_new": 13}, headers=auth)

    body = client.get("/stats").json()
    assert body["total_books"] == 13
    assert body["total_categories"] == 6
    assert body["books_in_stock"] == 12
    assert body["min_price"] == 5.0 and body["max_price"] == 21.0
    assert body["avg_price"] == round((sum(range(10, 22)) + 5) / 13, 2)
    assert sum(body["rating_distribution"].values()) == 13
    assert len(body["top_categories"]) == 5
    assert body["top_categories"][0] == {"name": "Cat0", "total_books": 3, "avg_price": round((10 + 16 + 5) / 3, 2)}
    assert body["last_run"]["id"] == rid and body["last_run"]["status"] == "success"
