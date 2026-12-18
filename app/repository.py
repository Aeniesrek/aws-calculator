"""計算履歴の保存層（Repositoryパターン）。

アプリ本体はこのインターフェースだけに依存する。
保存先を変えたいとき（例: Aurora/PostgreSQL）は、新しいクラスを
追加して get_repository() で切り替えるだけでよい。
"""

from __future__ import annotations

import os
import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Protocol


@dataclass(frozen=True)
class HistoryEntry:
    id: str
    expression: str
    result: str
    created_at: str  # ISO8601 (UTC)

    @classmethod
    def new(cls, expression: str, result: str) -> HistoryEntry:
        return cls(
            id=uuid.uuid4().hex,
            expression=expression,
            result=result,
            created_at=datetime.now(UTC).isoformat(timespec="milliseconds"),
        )

    def to_dict(self) -> dict:
        return asdict(self)


class HistoryRepository(Protocol):
    def add(self, entry: HistoryEntry) -> None: ...

    def list_recent(self, limit: int = 20) -> list[HistoryEntry]: ...

    def ping(self) -> bool: ...


class InMemoryHistoryRepository:
    """ローカル開発・テスト用。プロセスが終われば消える。"""

    def __init__(self) -> None:
        self._items: list[HistoryEntry] = []
        self._lock = threading.Lock()

    def add(self, entry: HistoryEntry) -> None:
        with self._lock:
            self._items.append(entry)

    def list_recent(self, limit: int = 20) -> list[HistoryEntry]:
        with self._lock:
            return sorted(self._items, key=lambda e: e.created_at, reverse=True)[:limit]

    def ping(self) -> bool:
        return True


class DynamoDBHistoryRepository:
    """本番用。DynamoDBは自動で複数AZに複製されるため可用性が高い。

    テーブル設計:
      pk (S) = "HISTORY"             ... 将来ユーザー別にするなら "USER#<id>" に
      sk (S) = "<created_at>#<id>"   ... 時刻順に並ぶ
    """

    PARTITION = "HISTORY"

    def __init__(self, table_name: str, region: str | None = None) -> None:
        import boto3  # 本番時のみ必要

        self._table = boto3.resource("dynamodb", region_name=region).Table(table_name)

    def add(self, entry: HistoryEntry) -> None:
        self._table.put_item(
            Item={
                "pk": self.PARTITION,
                "sk": f"{entry.created_at}#{entry.id}",
                **entry.to_dict(),
            }
        )

    def list_recent(self, limit: int = 20) -> list[HistoryEntry]:
        from boto3.dynamodb.conditions import Key

        resp = self._table.query(
            KeyConditionExpression=Key("pk").eq(self.PARTITION),
            ScanIndexForward=False,
            Limit=limit,
        )
        return [
            HistoryEntry(
                id=item["id"],
                expression=item["expression"],
                result=item["result"],
                created_at=item["created_at"],
            )
            for item in resp.get("Items", [])
        ]

    def ping(self) -> bool:
        self._table.load()
        return True


def get_repository() -> HistoryRepository:
    backend = os.getenv("HISTORY_BACKEND", "memory").lower()
    if backend == "dynamodb":
        return DynamoDBHistoryRepository(
            table_name=os.environ["HISTORY_TABLE_NAME"],
            region=os.getenv("AWS_REGION"),
        )
    if backend == "memory":
        return InMemoryHistoryRepository()
    raise ValueError(f"未知のHISTORY_BACKEND: {backend}")
