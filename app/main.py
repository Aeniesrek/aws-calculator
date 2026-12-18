"""電卓Webアプリ（FastAPI）。

【このファイルの役割】
Webサーバーの「注文窓口」。ブラウザから「このURLにこういうリクエストが来たら、こう返す」を決めている。
実際の計算は calculator.py、履歴の保存は repository.py に任せ、ここはその受け渡しに専念する。
"""

from __future__ import annotations

import logging  # ログ（業務日誌）を出すための標準ライブラリ
import os  # 環境変数を読むための標準ライブラリ
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.calculator import MAX_EXPRESSION_LENGTH, CalculationError, calculate
from app.repository import HistoryEntry, HistoryRepository, get_repository

# ログの設定。環境変数 LOG_LEVEL がなければ INFO（普通の情報以上）を出す。
# AWS 上では、ここで出したログが CloudWatch Logs（業務日誌）に保存される。
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("calculator")

# 画面ファイル（HTML/CSS/JS）が入っているフォルダの場所。
#   __file__ ＝ このファイル自身の場所。その親フォルダ(app/)の下の static/ を指す。
STATIC_DIR = Path(__file__).parent / "static"
# アプリのバージョン。デプロイ時に GitHub のコミットID が入り、画面の一番下に表示される。
APP_VERSION = os.getenv("APP_VERSION", "local")

# Webアプリ本体を作る。uvicorn というサーバーがこの `app` を動かす。
app = FastAPI(title="AWS Calculator", version=APP_VERSION)
# /static/〜 で始まるURLには、static フォルダのファイルをそのまま返す（CSS や JS の配信）。
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# 履歴の保存係（リポジトリ）を作る関数。
# @lru_cache を付けると、2回目以降は1回目に作ったものを使い回す（毎回つなぎ直さないので速い）。
@lru_cache
def _repository() -> HistoryRepository:
    return get_repository()


# 「依存性注入（Dependency Injection）」用の関数。
# 各APIは「保存係をください」と宣言するだけで、FastAPI がこの関数を呼んで渡してくれる。
# テストのときは、この関数を差し替えて「メモリに保存する係」を渡している（tests/unit/test_api.py）。
def repository_dep() -> HistoryRepository:
    return _repository()


# 「Repo と書いたら、repository_dep() で作った保存係が自動で入る」という型の別名。
Repo = Annotated[HistoryRepository, Depends(repository_dep)]


# リクエストの形（ブラウザから届くデータ）の定義。
# pydantic が自動で中身をチェックし、形が違えば 422 エラーを返してくれる。
#   例: {"expression": "1+2"}
class CalculateRequest(BaseModel):
    expression: str = Field(..., max_length=MAX_EXPRESSION_LENGTH)  # ... ＝ 必須項目という意味


# レスポンスの形（ブラウザに返すデータ）の定義。
#   例: {"expression": "1+2", "result": "3"}
class CalculateResponse(BaseModel):
    expression: str
    result: str


# ---- ここから下が「URLごとの処理」 ------------------------------------------
# @app.get("/xxx") ＝「GET /xxx が来たら、すぐ下の関数を実行する」という印（デコレータ）。


# トップページ。電卓の画面（index.html）を返す。
# include_in_schema=False ＝ API の説明書ページ（/docs）には載せない。
@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health() -> dict:
    """ALBのヘルスチェック用。DBに依存させない（DB障害で全台落ちるのを防ぐ）。"""
    # 受付係（ALB）が15秒ごとに「元気？」と聞きに来る。200 OK を返せば「元気」と判断される。
    return {"status": "ok", "version": APP_VERSION}


# 計算API。ブラウザの「=」ボタンから呼ばれる。
#   req  ＝ 届いたデータ（CalculateRequest の形にチェック済み）
#   repo ＝ 履歴の保存係（FastAPI が自動で渡してくれる）
@app.post("/api/calculate", response_model=CalculateResponse)
def api_calculate(req: CalculateRequest, repo: Repo) -> CalculateResponse:
    # ① 計算する。式が不正なら 400（入力の間違い）としてエラーメッセージを返す。
    try:
        result = calculate(req.expression)
    except CalculationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    # ② 履歴に記録する。
    try:
        repo.add(HistoryEntry.new(req.expression, result))
    except Exception:  # 記録に失敗しても計算結果は返す
        # logger.exception はエラーの詳しい内容（どこで失敗したか）もログに残す。
        logger.exception("履歴の保存に失敗しました")
    # ③ 計算結果を返す。
    return CalculateResponse(expression=req.expression, result=result)


# 履歴API。新しい順に limit 件を返す。例: /api/history?limit=5
@app.get("/api/history")
def api_history(repo: Repo, limit: int = 20) -> list[dict]:
    # 件数を 1〜100 の範囲に収める（-5 や 99999 を指定されても安全なように）。
    limit = max(1, min(limit, 100))
    try:
        entries = repo.list_recent(limit)
    except Exception as exc:
        # データベースに一時的につながらないときは、503（今は使えません）と分かりやすく返す。
        logger.exception("履歴の取得に失敗しました")
        raise HTTPException(status_code=503, detail="履歴を取得できませんでした") from exc
    return [e.to_dict() for e in entries]
