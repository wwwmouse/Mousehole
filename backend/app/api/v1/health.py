# 接口职责：健康检查（含数据库连通性），供前端与运维探活。

from __future__ import annotations

from fastapi import APIRouter, Request
from sqlalchemy import text

from app.api.deps import DbSession

router = APIRouter()


@router.get("/health")
def health(request: Request, db: DbSession) -> dict:
    database = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # pragma: no cover - depends on runtime environment
        database = "unavailable"
    return {
        "status": "ok",
        "app": "mousehole",
        "version": request.app.version,
        "database": database,
    }
