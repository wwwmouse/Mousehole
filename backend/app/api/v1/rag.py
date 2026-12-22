# 接口职责：知识库索引任务：创建 / 查询 / 重试 / 取消 / 活跃任务列表。
# 说明：业务规则在 rag/service.py 与 rag/queue.py；本层只做参数透传与 DTO。

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Response, status
from pydantic import BaseModel, Field

from app.api.deps import DbSession
from app.modules.file import service as file_service
from app.modules.rag import chunk_service, service as rag_service
from app.modules.rag.schemas import (
    ChunkListRead,
    ChunkUpdate,
    FileChunkRead,
    IndexJobRead,
    QaChunkCreate,
)

router = APIRouter()


@router.post(
    "/files/{file_id}/index",
    response_model=IndexJobRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_index(
    file_id: uuid.UUID,
    db: DbSession,
    reparse: bool = Query(default=False),
) -> IndexJobRead:
    """创建知识库索引任务：页面准备、分块、嵌入、打标都由 worker 异步完成。"""
    return IndexJobRead.model_validate(
        rag_service.start_job(db, file_id, reparse=reparse)
    )


@router.get(
    "/files/{file_id}/index",
    response_model=IndexJobRead | None,
)
def get_latest_index(
    file_id: uuid.UUID, db: DbSession
) -> IndexJobRead | None:
    job = rag_service.latest_job(db, file_id)
    return IndexJobRead.model_validate(job) if job else None


@router.post(
    "/files/{file_id}/index/retry", response_model=IndexJobRead
)
def retry_index(file_id: uuid.UUID, db: DbSession) -> IndexJobRead:
    """重试失败/已取消的任务；其他状态返回 409。"""
    return IndexJobRead.model_validate(rag_service.retry_job(db, file_id))


@router.post(
    "/files/{file_id}/index/cancel", response_model=IndexJobRead
)
def cancel_index(file_id: uuid.UUID, db: DbSession) -> IndexJobRead:
    """取消排队中（立即）或运行中（下一个检查点）的任务。"""
    return IndexJobRead.model_validate(rag_service.cancel_job(db, file_id))


@router.get("/knowledge/jobs/active", response_model=list[IndexJobRead])
def list_active_jobs(db: DbSession) -> list[IndexJobRead]:
    """Library 浮窗进度：所有排队/运行中的知识库任务。"""
    return [
        IndexJobRead.model_validate(job)
        for job in rag_service.active_jobs(db)
    ]


class LibrarySearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=12, ge=1, le=50)
    file_ids: list[uuid.UUID] | None = None


@router.post("/rag/search")
def search_library(payload: LibrarySearchRequest, db: DbSession) -> dict:
    """全局资料库内容快查（免建 Task；Embedding 不可用时自动降级词法检索）。"""
    return rag_service.search_library(
        db,
        payload.query,
        limit=payload.limit,
        file_ids=payload.file_ids,
    )


# --- 切片治理（HITL）-------------------------------------------------------


@router.get("/files/{file_id}/chunks", response_model=ChunkListRead)
def list_file_chunks(
    file_id: uuid.UUID,
    db: DbSession,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    kind: str | None = None,
) -> ChunkListRead:
    file_service.get_file(db, file_id)
    total, rows = chunk_service.list_chunks(
        db, file_id, offset=offset, limit=limit, kind=kind
    )
    return ChunkListRead(
        total=total,
        offset=offset,
        limit=limit,
        items=[FileChunkRead.model_validate(row) for row in rows],
    )


@router.get(
    "/files/{file_id}/chunks/{chunk_id}", response_model=FileChunkRead
)
def get_file_chunk(
    file_id: uuid.UUID, chunk_id: uuid.UUID, db: DbSession
) -> FileChunkRead:
    """按 ID 获取单条切片，供前端引用溯源抽屉高亮展示与跨页定位。"""
    file_service.get_file(db, file_id)
    chunk = chunk_service.get_chunk(db, file_id, chunk_id)
    pos = chunk_service.get_chunk_position(db, chunk)
    return FileChunkRead.model_validate(chunk).model_copy(update={"position": pos})


@router.patch(
    "/files/{file_id}/chunks/{chunk_id}", response_model=FileChunkRead
)
def update_file_chunk(
    file_id: uuid.UUID,
    chunk_id: uuid.UUID,
    payload: ChunkUpdate,
    db: DbSession,
) -> FileChunkRead:
    """编辑切片并同步重嵌入；嵌入失败时整条修改不落库。"""
    file_service.get_file(db, file_id)
    chunk = chunk_service.get_chunk(db, file_id, chunk_id)
    updated = chunk_service.update_chunk(db, chunk, payload.text)
    return FileChunkRead.model_validate(updated)


@router.post(
    "/files/{file_id}/chunks",
    response_model=FileChunkRead,
    status_code=status.HTTP_201_CREATED,
)
def create_file_chunk(
    file_id: uuid.UUID, payload: QaChunkCreate, db: DbSession
) -> FileChunkRead:
    """人工 QA 补丁：重索引时永久保留，并参与召回。"""
    file_row = file_service.get_file(db, file_id)
    chunk = chunk_service.create_qa_chunk(
        db,
        file_row,
        question=payload.question,
        answer=payload.answer,
    )
    return FileChunkRead.model_validate(chunk)


@router.delete(
    "/files/{file_id}/chunks/{chunk_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_file_chunk(
    file_id: uuid.UUID, chunk_id: uuid.UUID, db: DbSession
) -> Response:
    file_service.get_file(db, file_id)
    chunk = chunk_service.get_chunk(db, file_id, chunk_id)
    chunk_service.delete_chunk(db, chunk)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
