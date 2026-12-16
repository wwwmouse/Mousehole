# 模块职责：定义 RAG 索引任务的 API DTO。
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class FileChunkRead(BaseModel):
    """切片治理视图：结构信息、来源类型、人工标记与正文。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    file_id: uuid.UUID
    chunk_index: int
    page_start: int
    page_end: int
    heading_path: str | None = None
    block_type: str
    chunk_kind: str
    is_manual: bool
    text: str
    char_count: int
    content_hash: str
    created_at: datetime
    updated_at: datetime | None = None
    position: int | None = None


class ChunkListRead(BaseModel):
    total: int
    offset: int
    limit: int
    items: list[FileChunkRead]


class ChunkUpdate(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)


class QaChunkCreate(BaseModel):
    question: str = Field(min_length=1, max_length=1_000)
    answer: str = Field(min_length=1, max_length=5_000)


class IndexJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    file_id: uuid.UUID
    status: str
    # 流水线阶段：queued / prepare_pages / normalize / chunk / embed / done。
    stage: str = "queued"
    embedding_model: str
    total_chunks: int
    processed_chunks: int
    # 页级进度与分流统计（PDF 大文件处理时前端展示）。
    total_pages: int = 0
    processed_pages: int = 0
    native_pages: int = 0
    ocr_pages: int = 0
    failed_pages: int = 0
    current_page: int | None = None
    current_route: str | None = None
    attempts: int = 0
    max_attempts: int = 3
    cancel_requested: bool = False
    error: str | None
    error_code: str | None = None
    retryable: bool = True
    retry_hint: str | None = None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
