# 模块职责：定义 RAG 索引任务的 API DTO。
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class IndexJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    file_id: uuid.UUID
    status: str
    embedding_model: str
    total_chunks: int
    processed_chunks: int
    error: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
