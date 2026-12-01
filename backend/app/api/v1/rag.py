# 接口职责：文件 RAG 索引任务：创建/查询进度。

from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from app.api.deps import DbSession
from app.modules.rag import service as rag_service
from app.modules.rag.schemas import IndexJobRead

router = APIRouter()


@router.post(
    "/files/{file_id}/index",
    response_model=IndexJobRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_index(file_id: uuid.UUID, db: DbSession) -> IndexJobRead:
    job = rag_service.start_job(db, file_id)
    return IndexJobRead.model_validate(job)


@router.get(
    "/files/{file_id}/index",
    response_model=IndexJobRead | None,
)
def get_latest_index(
    file_id: uuid.UUID, db: DbSession
) -> IndexJobRead | None:
    job = rag_service.latest_job(db, file_id)
    return IndexJobRead.model_validate(job) if job else None
