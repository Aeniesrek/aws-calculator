"""電卓Webアプリ（FastAPI）。"""

from __future__ import annotations

import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.calculator import MAX_EXPRESSION_LENGTH, CalculationError, calculate
from app.repository import HistoryEntry, HistoryRepository, get_repository

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("calculator")

STATIC_DIR = Path(__file__).parent / "static"
APP_VERSION = os.getenv("APP_VERSION", "local")

app = FastAPI(title="AWS Calculator", version=APP_VERSION)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@lru_cache
def _repository() -> HistoryRepository:
    return get_repository()


def repository_dep() -> HistoryRepository:
    return _repository()


Repo = Annotated[HistoryRepository, Depends(repository_dep)]


class CalculateRequest(BaseModel):
    expression: str = Field(..., max_length=MAX_EXPRESSION_LENGTH)


class CalculateResponse(BaseModel):
    expression: str
    result: str


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health() -> dict:
    """ALBのヘルスチェック用。DBに依存させない（DB障害で全台落ちるのを防ぐ）。"""
    return {"status": "ok", "version": APP_VERSION}


@app.post("/api/calculate", response_model=CalculateResponse)
def api_calculate(req: CalculateRequest, repo: Repo) -> CalculateResponse:
    try:
        result = calculate(req.expression)
    except CalculationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        repo.add(HistoryEntry.new(req.expression, result))
    except Exception:  # 記録に失敗しても計算結果は返す
        logger.exception("履歴の保存に失敗しました")
    return CalculateResponse(expression=req.expression, result=result)


@app.get("/api/history")
def api_history(repo: Repo, limit: int = 20) -> list[dict]:
    limit = max(1, min(limit, 100))
    return [e.to_dict() for e in repo.list_recent(limit)]
