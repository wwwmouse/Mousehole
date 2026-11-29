# 模块职责：封装 RAG 分片、embedding 和索引任务的数据库操作。
# 对外函数：
# - create_job / get_job / latest_job / active_job：索引任务查询与创建。
# - mark_started / mark_progress / mark_completed / mark_failed：任务状态。
# - add_chunk / add_embedding / list_chunks_with_embeddings：分片与向量读写。
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.modules.rag.models import ChunkEmbedding, FileChunk, IndexJob


def create_job(
    session: Session,
    *,
    file_id: uuid.UUID,
    embedding_model: str,
) -> IndexJob:
    job = IndexJob(
        file_id=file_id,
        status="pending",
        embedding_model=embedding_model,
    )
    session.add(job)
    session.flush()
    return job


def get_job(session: Session, job_id: uuid.UUID) -> IndexJob | None:
    return session.get(IndexJob, job_id)


def latest_job(session: Session, file_id: uuid.UUID) -> IndexJob | None:
    return session.scalars(
        select(IndexJob)
        .where(IndexJob.file_id == file_id)
        .order_by(IndexJob.created_at.desc())
    ).first()


def active_job(session: Session, file_id: uuid.UUID) -> IndexJob | None:
    return session.scalars(
        select(IndexJob)
        .where(
            IndexJob.file_id == file_id,
            IndexJob.status.in_(("pending", "running")),
        )
        .order_by(IndexJob.created_at.desc())
    ).first()


def mark_started(
    session: Session, job: IndexJob, total_chunks: int
) -> None:
    job.status = "running"
    job.started_at = datetime.now(timezone.utc)
    job.total_chunks = total_chunks
    job.processed_chunks = 0
    session.flush()


def mark_progress(session: Session, job: IndexJob, processed: int) -> None:
    job.processed_chunks = processed
    session.flush()


def mark_completed(session: Session, job: IndexJob) -> None:
    job.status = "completed"
    job.completed_at = datetime.now(timezone.utc)
    job.error = None
    session.flush()


def mark_failed(session: Session, job: IndexJob, error: str) -> None:
    job.status = "failed"
    job.completed_at = datetime.now(timezone.utc)
    job.error = error[:4000]
    session.flush()


def delete_chunks(session: Session, file_id: uuid.UUID) -> None:
    """删除文件现有分片；chunk_embeddings 由 FK CASCADE 清理。"""
    session.execute(
        delete(FileChunk).where(FileChunk.file_id == file_id)
    )


def add_chunk(
    session: Session,
    *,
    file_id: uuid.UUID,
    chunk_index: int,
    page_start: int,
    page_end: int,
    text: str,
    char_count: int,
    content_hash: str,
) -> FileChunk:
    chunk = FileChunk(
        file_id=file_id,
        chunk_index=chunk_index,
        page_start=page_start,
        page_end=page_end,
        text=text,
        char_count=char_count,
        content_hash=content_hash,
    )
    session.add(chunk)
    session.flush()
    return chunk


def add_embedding(
    session: Session,
    *,
    chunk_id: uuid.UUID,
    model: str,
    vector: list[float],
) -> ChunkEmbedding:
    embedding = ChunkEmbedding(
        chunk_id=chunk_id,
        model=model,
        dimensions=len(vector),
        vector=vector,
    )
    session.add(embedding)
    session.flush()
    return embedding


def list_chunks(session: Session, file_id: uuid.UUID) -> list[FileChunk]:
    return list(
        session.scalars(
            select(FileChunk)
            .where(FileChunk.file_id == file_id)
            .order_by(FileChunk.chunk_index)
        )
    )


def list_page_window_chunks(
    session: Session,
    file_id: uuid.UUID,
    *,
    page_start: int,
    page_end: int,
    window: int = 1,
) -> list[FileChunk]:
    """取命中页附近的分片，用于表格/跨页问题的邻页扩展。"""
    low = max(1, page_start - max(0, window))
    high = page_end + max(0, window)
    return list(
        session.scalars(
            select(FileChunk)
            .where(
                FileChunk.file_id == file_id,
                FileChunk.page_start >= low,
                FileChunk.page_start <= high,
            )
            .order_by(FileChunk.chunk_index)
        )
    )


def chunk_count(session: Session, file_ids: list[uuid.UUID]) -> int:
    if not file_ids:
        return 0
    return int(
        session.scalar(
            select(func.count())
            .select_from(FileChunk)
            .where(FileChunk.file_id.in_(file_ids))
        )
        or 0
    )


def list_chunks_with_embeddings(
    session: Session,
    file_ids: list[uuid.UUID],
    *,
    model: str,
) -> list[tuple[FileChunk, ChunkEmbedding]]:
    if not file_ids:
        return []
    rows = session.execute(
        select(FileChunk, ChunkEmbedding)
        .join(ChunkEmbedding, ChunkEmbedding.chunk_id == FileChunk.id)
        .where(
            FileChunk.file_id.in_(file_ids),
            ChunkEmbedding.model == model,
        )
        .order_by(FileChunk.file_id, FileChunk.chunk_index)
    ).all()
    return [(row[0], row[1]) for row in rows]


def recover_interrupted_jobs(session: Session) -> int:
    jobs = list(
        session.scalars(
            select(IndexJob).where(IndexJob.status == "running")
        )
    )
    for job in jobs:
        job.status = "failed"
        job.completed_at = datetime.now(timezone.utc)
        job.error = "索引任务被进程重启中断"
    session.flush()
    return len(jobs)


def mark_file_jobs_stale(
    session: Session, file_id: uuid.UUID, message: str
) -> None:
    """页文本变化后，旧索引不能再被当成有效结果。"""
    jobs = list(
        session.scalars(
            select(IndexJob).where(
                IndexJob.file_id == file_id,
                IndexJob.status == "completed",
            )
        )
    )
    for job in jobs:
        job.status = "failed"
        job.completed_at = datetime.now(timezone.utc)
        job.error = message[:4000]
    session.flush()
