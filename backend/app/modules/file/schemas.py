# 模块职责：文件相关 API DTO（含 Task 文件上下文响应）。

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.shared.enums import FILE_DOC_TYPES


class FileProfileRead(BaseModel):
    """文档画像：物理属性 + 自动标签 + 人工修正状态。"""

    model_config = ConfigDict(from_attributes=True)

    file_id: uuid.UUID
    doc_type: str | None = None
    keywords: list[str] | None = None
    summary: str | None = None
    language: str | None = None
    page_count: int = 0
    section_count: int = 0
    table_count: int = 0
    word_count: int = 0
    sheet_count: int = 0
    meta_status: str
    meta_model: str | None = None
    meta_error: str | None = None
    meta_updated_at: datetime | None = None
    user_edited: bool = False
    updated_at: datetime | None = None


class FileProfileUpdate(BaseModel):
    """人工修改标签；只接受可编辑字段，物理属性不可改。"""

    doc_type: str | None = None
    keywords: list[str] | None = None
    summary: str | None = Field(default=None, max_length=500)

    @field_validator("doc_type")
    @classmethod
    def _check_doc_type(cls, value: str | None) -> str | None:
        if value is not None and value not in FILE_DOC_TYPES:
            raise ValueError("非法的文档类型")
        return value

    @field_validator("keywords")
    @classmethod
    def _clean_keywords(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned: list[str] = []
        for item in value:
            text = str(item).strip()[:20]
            if text and text not in cleaned:
                cleaned.append(text)
        return cleaned[:12]


class FileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    file_type: str
    mime_type: str
    size: int
    content_hash: str
    status: str
    is_temporary: bool = False
    owner_project_id: uuid.UUID | None = None
    # 文档画像摘要：列表接口批量填充，用于展示类型与关键词 chips。
    doc_type: str | None = None
    keywords: list[str] | None = None
    created_at: datetime
    updated_at: datetime


class FileDetail(FileRead):
    references: list["FileReference"] = Field(default_factory=list)
    profile: FileProfileRead | None = None


class FileReference(BaseModel):
    kind: str  # project | task
    id: uuid.UUID
    name: str


class FileContentRead(BaseModel):
    file: FileRead
    text: str
    truncated: bool


# --- Phase 1: Task file context schemas (append-only) ---

from typing import Literal  # noqa: E402


class TaskFileEntry(BaseModel):
    """One file available to a Task, with where it came from."""

    file: FileRead
    source: Literal["project_inherited", "task_added"]


class TaskFilesResponse(BaseModel):
    """Effective file context of a Task (available context, not execution input)."""

    available: list[TaskFileEntry] = Field(default_factory=list)
    excluded: list[FileRead] = Field(default_factory=list)
    project_file_count: int = 0
    task_include_count: int = 0
    task_exclude_count: int = 0


class TaskFileOverrideRequest(BaseModel):
    file_id: uuid.UUID
    action: Literal["include", "exclude"]


FileDetail.model_rebuild()
