# 模块职责：定义 RAG 分片、向量和索引任务表。
# 对外类型：
# - FileChunk：页级文本切出的可索引块。
# - ChunkEmbedding：某个分片的 embedding 向量。
# - IndexJob：一次文件索引任务的进度与结果。
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base
from app.infrastructure.database.mixins import TimestampMixin
from app.shared.db_types import UUIDType


class FileChunk(Base):
    """一个可索引文本块；页码与章节路径共同构成引用依据。"""

    __tablename__ = "file_chunks"
    __table_args__ = (
        UniqueConstraint("file_id", "chunk_index", name="file_chunk_unique"),
        CheckConstraint(
            "block_type IN ('paragraph', 'list', 'table', 'code', "
            "'math', 'table_page', 'mixed')",
            name="file_chunk_block_type_valid",
        ),
        CheckConstraint(
            "chunk_kind IN ('auto', 'manual', 'qa')",
            name="file_chunk_kind_valid",
        ),
        Index("ix_file_chunks_file_id_kind", "file_id", "chunk_kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType,
        ForeignKey("files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    page_start: Mapped[int] = mapped_column(Integer, nullable=False)
    page_end: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 所属章节路径（如「第2章 > 2.1 培养目标」）；非分页文档用它代替页码。
    heading_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # Markdown 结构类型：表格/代码/公式是原子块，不允许在内部截断。
    block_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="paragraph", server_default="paragraph"
    )
    # auto=自动分块，manual=人工新增，qa=人工 QA 补丁；重索引只重建 auto。
    chunk_kind: Mapped[str] = mapped_column(
        String(20), nullable=False, default="auto", server_default="auto"
    )
    is_manual: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class ChunkEmbedding(Base):
    __tablename__ = "chunk_embeddings"
    __table_args__ = (
        UniqueConstraint(
            "chunk_id", "model", name="chunk_embedding_unique"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType,
        ForeignKey("file_chunks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    vector: Mapped[list[float]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class IndexJob(TimestampMixin, Base):
    """知识库流水线任务：分块/嵌入/打标的进度、租约与重试状态。

    PostgreSQL 下通过 `FOR UPDATE SKIP LOCKED` 领取任务；进程重启后由心跳
    回收，避免任务永久卡在 running。
    """

    __tablename__ = "index_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed', 'cancelled')",
            name="index_job_status_valid",
        ),
        CheckConstraint(
            "stage IN ('queued', 'prepare_pages', 'normalize', 'chunk', "
            "'embed', 'done', 'unknown')",
            name="index_job_stage_valid",
        ),
        Index("ix_index_jobs_status_next_run", "status", "next_run_at"),
        Index(
            "uq_index_jobs_active_file",
            "file_id",
            unique=True,
            sqlite_where=text("status IN ('pending', 'running')"),
            postgresql_where=text("status IN ('pending', 'running')"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType,
        ForeignKey("files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )
    # 流水线阶段：queued → prepare_pages → normalize → chunk → embed → done。
    stage: Mapped[str] = mapped_column(
        String(20), nullable=False, default="queued", server_default="queued"
    )
    embedding_model: Mapped[str] = mapped_column(String(100), nullable=False)
    total_chunks: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    processed_chunks: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # 页级进度与分流统计：大 PDF 处理期间前端需要看到当前页与 text/ocr 分流。
    total_pages: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    processed_pages: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    native_pages: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    ocr_pages: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    failed_pages: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    current_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 当前处理页的分流策略：text / ocr。
    current_route: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # 队列租约：worker 领取后写 locked_by/locked_at，处理期间持续更新心跳。
    locked_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    next_run_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    max_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=3, server_default="3"
    )
    cancel_requested: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 机器可读失败码 + 中文重试建议；前端据此展示兜底文案。
    error_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    retryable: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    retry_hint: Mapped[str | None] = mapped_column(String(200), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
