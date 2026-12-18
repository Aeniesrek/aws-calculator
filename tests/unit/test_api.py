import pytest
from fastapi.testclient import TestClient

from app.main import app, repository_dep
from app.repository import InMemoryHistoryRepository


@pytest.fixture
def client():
    repo = InMemoryHistoryRepository()
    app.dependency_overrides[repository_dep] = lambda: repo
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_index(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "AWS Calculator" in res.text


def test_calculate_and_history(client):
    res = client.post("/api/calculate", json={"expression": "1+2"})
    assert res.status_code == 200
    assert res.json() == {"expression": "1+2", "result": "3"}

    client.post("/api/calculate", json={"expression": "3*3"})
    history = client.get("/api/history").json()
    assert [h["result"] for h in history] == ["9", "3"]  # 新しい順


def test_calculate_error_is_not_recorded(client):
    res = client.post("/api/calculate", json={"expression": "1/0"})
    assert res.status_code == 400
    assert "0で割る" in res.json()["detail"]
    assert client.get("/api/history").json() == []


def test_history_limit(client):
    for i in range(5):
        client.post("/api/calculate", json={"expression": f"{i}+0"})
    assert len(client.get("/api/history?limit=2").json()) == 2
