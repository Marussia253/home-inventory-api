from datetime import date
import pytest
from fastapi.testclient import TestClient
from main import app, today

base = dict(name=" Рис ", category="Крупы", quantity=1, minimum=1, unit="кг")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    app.dependency_overrides[today] = lambda: date(2026, 12, 30)
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_crud(client):
    assert client.get("/products").json()["items"] == []
    r = client.post("/products", json=base)
    assert r.status_code == 201 and r.json()["name"] == "Рис"
    url = f"/products/{r.json()['id']}"
    assert client.get(url).json() == client.get("/products").json()["items"][0] == r.json()
    assert client.put(url, json=dict(base, name="Овёс")).json()["name"] == "Овёс"
    assert client.get(url).json()["name"] == "Овёс"
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == client.delete(url).status_code == 404
    assert client.put(url, json=base).status_code == 404
    assert client.patch(url+"/quantity", json={"delta": 1}).status_code == 404


def test_stock(client):
    client.post("/products", json=base)
    assert not client.get("/products").json()["shopping"]
    url = "/products/1/quantity"
    assert client.patch(url, json={"delta": -0.3}).json()["quantity"] == 0.7
    assert client.patch(url, json={"delta": -1}).status_code == 422
    client.post("/products", json=dict(base, quantity=2))
    data = client.get("/products").json()
    assert data["stats"] == dict(total=2, low=1, expired=0, soon=0)
    assert [(p["id"], p["needed"]) for p in data["shopping"]] == [(1, 0.3)]
    assert not client.patch(url, json={"delta": 0.3}).json()["low"]


@pytest.mark.parametrize("bad", [dict(name="  "), dict(unit=""), dict(category=" "),
    dict(quantity=-1), dict(minimum=-1), dict(quantity=True), dict(quantity=0.0001),
    dict(expiry="2026-02-29"), dict(expiry=0)])
def test_invalid(client, bad):
    assert client.post("/products", json={**base, **bad}).status_code == 422
    assert not client.get("/products").json()["items"]


@pytest.mark.parametrize("expiry,expired,soon", [
    (None, False, False), ("2026-12-29", True, False), ("2026-12-30", False, True),
    ("2027-01-02", False, True), ("2027-01-03", False, False)])
def test_dates(client, expiry, expired, soon):
    p = client.post("/products", json=dict(base, expiry=expiry)).json()
    assert (p["expired"], p["soon"]) == (expired, soon)
    stats = client.get("/products").json()["stats"]
    assert (stats["expired"], stats["soon"]) == (expired, soon)


def test_cors(client):
    for origin, code in [("https://marussia253.github.io", 200), ("https://example.org", 400)]:
        r = client.options("/products", headers={"Origin": origin,
            "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})
        assert r.status_code == code
