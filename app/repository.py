"""計算履歴の保存層（Repositoryパターン）。

アプリ本体はこのインターフェースだけに依存する。
保存先を変えたいとき（例: Aurora/PostgreSQL）は、新しいクラスを
追加して get_repository() で切り替えるだけでよい。

【かみくだいた説明】
「記録係」を2種類用意している。
  - InMemoryHistoryRepository  … パソコンのメモリに書く係。手軽だが、アプリを止めると消える（開発・テスト用）
  - DynamoDBHistoryRepository  … AWS のデータベース DynamoDB に書く係。消えない（本番用）
どちらも「add（記録する）」「list_recent（新しい順に読む）」という同じ仕事ができるので、
main.py はどちらの係が来ても同じように頼める。
"""

from __future__ import annotations

import os
import threading
import time  # 同時に複数の人が書き込んでも壊れないようにする「鍵」を使うため
import uuid  # 重複しないID（ランダムな文字列）を作るため
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Protocol


# 履歴1件分のデータ。
# @dataclass を付けると、項目を並べるだけでデータの入れ物クラスができる。
# frozen=True ＝ 作ったあとに中身を書き換えられない（うっかり変更の防止）。
@dataclass(frozen=True)
class HistoryEntry:
    id: str  # 1件ごとのID
    expression: str  # 式。例: "1+2"
    result: str  # 答え。例: "3"
    created_at: str  # ISO8601 (UTC)
    # ↑ 記録した日時。世界標準時(UTC)で "2026-01-01T00:00:00.000+00:00" のような形。

    # 新しい履歴を作る便利関数。IDと日時は自動で付ける。
    @classmethod
    def new(cls, expression: str, result: str) -> HistoryEntry:
        return cls(
            id=uuid.uuid4().hex,
            expression=expression,
            result=result,
            created_at=datetime.now(UTC).isoformat(timespec="milliseconds"),
        )

    # 辞書（{"id": ..., "expression": ...}）の形に変える。JSON で返すときに使う。
    def to_dict(self) -> dict:
        return asdict(self)


# 「記録係ならこの3つの仕事ができること」という約束事（インターフェース）。
# Protocol は「この形をしていれば仲間とみなす」という Python の仕組み。中身は書かない（... は省略の意味）。
class HistoryRepository(Protocol):
    def add(self, entry: HistoryEntry) -> None: ...  # 1件記録する

    def list_recent(self, limit: int = 20) -> list[HistoryEntry]: ...  # 新しい順に limit 件読む

    def ping(self) -> bool: ...  # つながるか確認する


class InMemoryHistoryRepository:
    """ローカル開発・テスト用。プロセスが終われば消える。"""

    def __init__(self) -> None:
        self._items: list[HistoryEntry] = []  # 履歴を入れておくリスト
        # 鍵。2人が同時にリストを触って中身が壊れるのを防ぐ（with self._lock: の間は1人ずつ）。
        self._lock = threading.Lock()

    def add(self, entry: HistoryEntry) -> None:
        with self._lock:
            self._items.append(entry)

    def list_recent(self, limit: int = 20) -> list[HistoryEntry]:
        with self._lock:
            # 日時の新しい順（reverse=True）に並べて、先頭から limit 件を返す。
            return sorted(self._items, key=lambda e: e.created_at, reverse=True)[:limit]

    def ping(self) -> bool:
        return True  # メモリは常に使えるので、いつも True


class DynamoDBHistoryRepository:
    """本番用。DynamoDBは自動で複数AZに複製されるため可用性が高い。

    テーブル設計:
      pk (S) = "HISTORY"             ... 将来ユーザー別にするなら "USER#<id>" に
      sk (S) = "<created_at>#<id>"   ... 時刻順に並ぶ
    """

    # 【DynamoDB のキーのかみくだいた説明】
    #   pk（パーティションキー）＝ ノートの「どの冊に書くか」。今は全員の履歴を "HISTORY" という1冊に書く。
    #   sk（ソートキー）        ＝ 冊の中での並び順。日時を先頭に入れているので、自動で時刻順に並ぶ。
    #   (S) は「文字列型」という意味。

    PARTITION = "HISTORY"

    def __init__(self, table_name: str, region: str | None = None, ttl_days: int = 30) -> None:
        import boto3  # 本番時のみ必要
        # ↑ boto3 ＝ Python から AWS を操作するための公式ライブラリ。

        # 接続先のテーブルを用意する。AWS へのログインは、ECS の社員証（タスクロール）で自動で行われる。
        self._table = boto3.resource("dynamodb", region_name=region).Table(table_name)
        # 履歴を自動で消すまでの日数。誰でも書き込めるので、無限に溜まらないようにする。
        self._ttl_seconds = ttl_days * 24 * 60 * 60

    def add(self, entry: HistoryEntry) -> None:
        # put_item ＝ 1件書き込む。キー(pk, sk)と、履歴の中身(id, expression, result, created_at)を保存。
        #   **entry.to_dict() は「辞書の中身を全部ここに展開する」という書き方。
        # expires_at ＝ 消してよい時刻（1970年からの秒数）。DynamoDB の TTL 機能が、過ぎたものを自動で消す。
        self._table.put_item(
            Item={
                "pk": self.PARTITION,
                "sk": f"{entry.created_at}#{entry.id}",
                **entry.to_dict(),
                "expires_at": int(time.time()) + self._ttl_seconds,
            }
        )

    def list_recent(self, limit: int = 20) -> list[HistoryEntry]:
        from boto3.dynamodb.conditions import Key

        # query ＝ 条件に合うデータを読む。
        #   pk が "HISTORY" のものを、sk の逆順（ScanIndexForward=False ＝ 新しい順）に、limit 件だけ。
        resp = self._table.query(
            KeyConditionExpression=Key("pk").eq(self.PARTITION),
            ScanIndexForward=False,
            Limit=limit,
        )
        # 読んだデータ（辞書）を HistoryEntry の形に詰め直して返す。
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
        # テーブルの情報を読みにいく。つながらなければここでエラーになる。
        # ※ 今のところ、アプリ本体からは呼ばれていない（テストでのみ使用）。
        self._table.load()
        return True


# 環境変数 HISTORY_BACKEND を見て、どちらの記録係を使うか決める。
#   未設定 または "memory"  → メモリ係（パソコンで動かすとき）
#   "dynamodb"              → DynamoDB 係（AWS で動かすとき。Terraform が設定する）
def get_repository() -> HistoryRepository:
    backend = os.getenv("HISTORY_BACKEND", "memory").lower()
    if backend == "dynamodb":
        return DynamoDBHistoryRepository(
            table_name=os.environ["HISTORY_TABLE_NAME"],
            region=os.getenv("AWS_REGION"),
            ttl_days=int(os.getenv("HISTORY_TTL_DAYS", "30")),
        )
    if backend == "memory":
        return InMemoryHistoryRepository()
    raise ValueError(f"未知のHISTORY_BACKEND: {backend}")
