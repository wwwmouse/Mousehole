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


def delete_auto_chunks(session: Session, file_id: uuid.UUID) -> None:
    """重建索引时只删自动切片；人工切片与 QA 补丁必须保留（HITL）。"""
    session.execute(
        delete(FileChunk).where(
            FileChunk.file_id == file_id,
            FileChunk.chunk_kind == "auto",
            FileChunk.is_manual.is_(False),
        )
    )


def list_active_jobs(session: Session, *, limit: int = 50) -> list[IndexJob]:
    """浮窗进度数据源：所有排队/运行中的任务。"""
    return list(
        session.scalars(
            select(IndexJob)
            .where(IndexJob.status.in_(("pending", "running")))
            .order_by(IndexJob.created_at, IndexJob.id)
            .limit(limit)
        )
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
    heading_path: str | None = None,
    block_type: str = "paragraph",
    chunk_kind: str = "auto",
    is_manual: bool = False,
) -> FileChunk:
    chunk = FileChunk(
        file_id=file_id,
        chunk_index=chunk_index,
        page_start=page_start,
        page_end=page_end,
        text=text,
        char_count=char_count,
        content_hash=content_hash,
        heading_path=heading_path,
        block_type=block_type,
        chunk_kind=chunk_kind,
        is_manual=is_manual,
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


MANUAL_INDEX_BASE = 1_000_000


def list_chunks_page(
    session: Session,
    file_id: uuid.UUID,
    *,
    offset: int = 0,
    limit: int = 50,
    kind: str | None = None,
) -> tuple[int, list[FileChunk]]:
    """切片列表分页；返回 (总数, 当前页)。"""
    count_stmt = select(func.count()).select_from(FileChunk).where(
        FileChunk.file_id == file_id
    )
    stmt = select(FileChunk).where(FileChunk.file_id == file_id)
    if kind:
        count_stmt = count_stmt.where(FileChunk.chunk_kind == kind)
        stmt = stmt.where(FileChunk.chunk_kind == kind)
    total = int(session.scalar(count_stmt) or 0)
    rows = list(
        session.scalars(
            stmt.order_by(FileChunk.chunk_index).offset(offset).limit(limit)
        )
    )
    return total, rows


def get_chunk(
    session: Session, file_id: uuid.UUID, chunk_id: uuid.UUID
) -> FileChunk | None:
    return session.scalars(
        select(FileChunk).where(
            FileChunk.id == chunk_id, FileChunk.file_id == file_id
        )
    ).first()


def get_chunk_position(
    session: Session, file_id: uuid.UUID, chunk_index: int
) -> int:
    """返回指定切片在文件切片列表（按 chunk_index 升序）中的 0-based 位置。"""
    return int(
        session.scalar(
            select(func.count())
            .select_from(FileChunk)
            .where(
                FileChunk.file_id == file_id,
                FileChunk.chunk_index < chunk_index,
            )
        )
        or 0
    )


def next_manual_index(session: Session, file_id: uuid.UUID) -> int:
    """人工/QA 切片从 1,000,000 起编号，避免与自动切片索引冲突。"""
    current = session.scalar(
        select(func.max(FileChunk.chunk_index)).where(
            FileChunk.file_id == file_id,
            FileChunk.chunk_index >= MANUAL_INDEX_BASE,
        )
    )
    if current is None:
        return MANUAL_INDEX_BASE
    return int(current) + 1


def upsert_embedding(
    session: Session,
    *,
    chunk_id: uuid.UUID,
    model: str,
    vector: list[float],
) -> ChunkEmbedding:
    """同一 chunk+model 只保留一条向量；编辑切片后重嵌入用。"""
    existing = session.scalars(
        select(ChunkEmbedding).where(
            ChunkEmbedding.chunk_id == chunk_id,
            ChunkEmbedding.model == model,
        )
    ).first()
    if existing is not None:
        existing.vector = vector
        existing.dimensions = len(vector)
        session.flush()
        return existing
    return add_embedding(
        session, chunk_id=chunk_id, model=model, vector=vector
    )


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


def indexed_file_ids(
    session: Session, file_ids: list[uuid.UUID]
) -> set[uuid.UUID]:
    """返回至少拥有一条切片的 file_id 集合，用于判断任务资料是否全部已索引。"""
    if not file_ids:
        return set()
    rows = session.scalars(
        select(FileChunk.file_id)
        .where(FileChunk.file_id.in_(file_ids))
        .distinct()
    ).all()
    return set(rows)


def list_all_indexed_file_ids(session: Session) -> list[uuid.UUID]:
    """返回全库所有至少拥有一条切片且处于 active 非私有状态的 file_id 列表。"""
    from app.modules.file.models import File

    return list(
        session.scalars(
            select(FileChunk.file_id)
            .join(File, File.id == FileChunk.file_id)
            .where(
                File.status == "active",
                File.is_temporary.is_(False),
                File.owner_task_id.is_(None),
                File.owner_project_id.is_(None),
            )
            .distinct()
        ).all()
    )


def list_chunks_for_files(
    session: Session,
    file_ids: list[uuid.UUID],
) -> list[FileChunk]:
    """按文件列表返回所有切片（不依赖 Embedding，用于词法降级检索）。"""
    if not file_ids:
        return []
    return list(
        session.scalars(
            select(FileChunk)
            .where(FileChunk.file_id.in_(file_ids))
            .order_by(FileChunk.file_id, FileChunk.chunk_index)
        ).all()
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
