# main.py（URL ごとの処理）のテスト。
# 本物のサーバーを起動せず、TestClient という「疑似ブラウザ」で URL にリクエストを送って確かめる。
import pytest
from fastapi.testclient import TestClient

from app.main import app, repository_dep
from app.repository import InMemoryHistoryRepository


# 各テストの前に実行される準備（fixture）。
#   ① メモリに保存する記録係を新しく作る（テストごとに空っぽから始まる）
#   ② dependency_overrides で、アプリが使う記録係をこれに差し替える（DynamoDB に接続しない）
#   ③ yield で疑似ブラウザをテストに渡す → テストが実行される
#   ④ 終わったら差し替えを元に戻す（片付け）
@pytest.fixture
def client():
    repo = InMemoryHistoryRepository()
    app.dependency_overrides[repository_dep] = lambda: repo
    yield TestClient(app)
    app.dependency_overrides.clear()


# /health が 200 OK と "ok" を返すこと（受付係の声かけに応えられるか）。
def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


# トップページ（電卓の画面）が表示できること。
def test_index(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "AWS Calculator" in res.text


# 計算でき、その結果が履歴に新しい順で残ること。
def test_calculate_and_history(client):
    res = client.post("/api/calculate", json={"expression": "1+2"})
    assert res.status_code == 200
    assert res.json() == {"expression": "1+2", "result": "3"}

    client.post("/api/calculate", json={"expression": "3*3"})
    history = client.get("/api/history").json()
    assert [h["result"] for h in history] == ["9", "3"]  # 新しい順


# エラーになった計算は、400 エラーを返し、履歴には残らないこと。
def test_calculate_error_is_not_recorded(client):
    res = client.post("/api/calculate", json={"expression": "1/0"})
    assert res.status_code == 400
    assert "0で割る" in res.json()["detail"]
    assert client.get("/api/history").json() == []


# 記録係が故障していても、計算結果はちゃんと返ること（main.py の大事な約束）。
def test_calculate_succeeds_even_if_saving_fails(client):
    class BrokenRepository(InMemoryHistoryRepository):
        def add(self, entry):
            raise RuntimeError("DB故障")

    app.dependency_overrides[repository_dep] = lambda: BrokenRepository()
    res = client.post("/api/calculate", json={"expression": "2*3"})
    assert res.status_code == 200
    assert res.json()["result"] == "6"


# 履歴が読めないときは、500（サーバーの不具合）ではなく 503（一時的に使えない）を返すこと。
def test_history_returns_503_when_db_is_down(client):
    class BrokenRepository(InMemoryHistoryRepository):
        def list_recent(self, limit=20):
            raise RuntimeError("DB故障")

    app.dependency_overrides[repository_dep] = lambda: BrokenRepository()
    res = client.get("/api/history")
    assert res.status_code == 503


# ?limit=2 を付けると、履歴が2件だけ返ること。
def test_history_limit(client):
    for i in range(5):
        client.post("/api/calculate", json={"expression": f"{i}+0"})
    assert len(client.get("/api/history?limit=2").json()) == 2
