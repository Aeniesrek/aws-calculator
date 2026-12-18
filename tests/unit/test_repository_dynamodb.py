"""DynamoDB保存層のテスト（motoでAWSを模擬するため、実AWSには接続しない）。"""

# moto ＝ AWS の「偽物」を作るライブラリ。
# with mock_aws(): の中では、boto3 の通信がすべて偽物に向かうので、
# お金もかからず、本物のデータを壊す心配もない。

import time

import boto3
import pytest
from moto import mock_aws

from app.repository import DynamoDBHistoryRepository, HistoryEntry, InMemoryHistoryRepository, get_repository

TABLE = "test-history"  # テスト用のテーブル名
REGION = "ap-northeast-1"  # 東京リージョン


# 準備（fixture）：偽物の AWS の中に、本番と同じ形（pk/sk）のテーブルを作り、記録係を渡す。
@pytest.fixture
def repo(monkeypatch):
    # 万一本物の AWS に接続しないよう、ダミーの鍵を環境変数に入れておく（テスト中だけ）。
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        # テーブルを作る。HASH ＝ pk（どの冊か）、RANGE ＝ sk（並び順）。
        boto3.client("dynamodb", region_name=REGION).create_table(
            TableName=TABLE,
            BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[
                {"AttributeName": "pk", "AttributeType": "S"},
                {"AttributeName": "sk", "AttributeType": "S"},
            ],
            KeySchema=[
                {"AttributeName": "pk", "KeyType": "HASH"},
                {"AttributeName": "sk", "KeyType": "RANGE"},
            ],
        )
        yield DynamoDBHistoryRepository(TABLE, region=REGION)


# 3件書いて「新しい順に2件」読むと、3件目→2件目の順に返ること。
def test_add_and_list_recent(repo):
    # 1秒ずつずらした日時で3件作る（id は "0", "1", "2"）。
    entries = [
        HistoryEntry(id=str(i), expression=f"{i}+1", result=str(i + 1), created_at=f"2026-01-01T00:00:0{i}.000+00:00")
        for i in range(3)
    ]
    for e in entries:
        repo.add(e)

    recent = repo.list_recent(limit=2)
    assert [e.id for e in recent] == ["2", "1"]
    assert recent[0] == entries[2]  # 中身も書いたときと同じであること


# 書き込んだ履歴に、自動削除の時刻（expires_at）が「今から約30日後」で付いていること。
def test_add_sets_expiry(repo):
    repo.add(HistoryEntry.new("1+1", "2"))
    item = boto3.resource("dynamodb", region_name=REGION).Table(TABLE).scan()["Items"][0]
    thirty_days = 30 * 24 * 60 * 60
    assert abs(int(item["expires_at"]) - (time.time() + thirty_days)) < 60


# 環境変数 HISTORY_BACKEND で、記録係が切り替わること。
def test_get_repository_switches_by_env(monkeypatch):
    monkeypatch.delenv("HISTORY_BACKEND", raising=False)
    assert isinstance(get_repository(), InMemoryHistoryRepository)  # 未設定ならメモリ

    monkeypatch.setenv("HISTORY_BACKEND", "dynamodb")
    monkeypatch.setenv("HISTORY_TABLE_NAME", TABLE)
    monkeypatch.setenv("AWS_REGION", REGION)
    assert isinstance(get_repository(), DynamoDBHistoryRepository)

    monkeypatch.setenv("HISTORY_BACKEND", "oracle")
    with pytest.raises(ValueError):
        get_repository()  # 知らない値はエラー


# テーブルにつながることを確認できること。
def test_ping(repo):
    assert repo.ping() is True
