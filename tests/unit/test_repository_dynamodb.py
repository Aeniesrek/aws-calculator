"""DynamoDB保存層のテスト（motoでAWSを模擬するため、実AWSには接続しない）。"""

import boto3
import pytest
from moto import mock_aws

from app.repository import DynamoDBHistoryRepository, HistoryEntry

TABLE = "test-history"
REGION = "ap-northeast-1"


@pytest.fixture
def repo(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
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


def test_add_and_list_recent(repo):
    entries = [
        HistoryEntry(id=str(i), expression=f"{i}+1", result=str(i + 1), created_at=f"2026-01-01T00:00:0{i}.000+00:00")
        for i in range(3)
    ]
    for e in entries:
        repo.add(e)

    recent = repo.list_recent(limit=2)
    assert [e.id for e in recent] == ["2", "1"]
    assert recent[0] == entries[2]


def test_ping(repo):
    assert repo.ping() is True
