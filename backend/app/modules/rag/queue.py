# 模块职责：知识库索引任务的持久化队列（PostgreSQL FOR UPDATE SKIP LOCKED）。
# 对外函数：
# - enqueue：为文件创建排队任务（同一文件同时只允许一个活动任务）。
# - claim：worker 原子领取一个到期任务（PG 用 SKIP LOCKED；SQLite 条件 UPDATE）。
# - heartbeat / set_stage / update_progress：处理期间写心跳、阶段与进度。
# - complete / fail / cancel / request_cancel / retry：状态流转。
# - reap_stale / recover_running：失联任务回收与进程重启恢复。
# 约定：
# - 状态：pending → running → completed / failed / cancelled；
# - 阶段：queued → prepare_pages → normalize → chunk → embed → done；
# - 失败必须带 error_code + retry_hint，取消不算失败。
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.rag import repository
from app.modules.rag.models import IndexJob
from app.shared.exceptions import ConflictError

STAGE_QUEUED = "queued"
STAGE_PREPARE_PAGES = "prepare_pages"
STAGE_NORMALIZE = "normalize"
STAGE_CHUNK = "chunk"
STAGE_EMBED = "embed"
STAGE_DONE = "done"

# 失败码 → 中文重试建议（后端返回，前端直接展示，避免文案分散）。
ERROR_HINTS: dict[str, str] = {
    "unsupported_format": "该格式暂不支持索引；请转换为 PDF / Word / Excel / Markdown 后重试。",
    "parse_error": "文档解析失败；请检查文件是否损坏，或另存为新格式后重试。",
    "ocr_unavailable": "OCR 模型不可用；请确认 Ollama / Qwen3-VL 已启动后重试。",
    "ocr_failed": "页面解析或 OCR 失败；请确认文档可正常读取且 OCR 服务可用后重试。",
    "embedding_failed": "Embedding 服务不可用；请确认 Ollama 与 bge-m3 就绪后重试。",
    "worker_lost": "处理进程中断；任务已自动重排或标记失败，可直接重试。",
    "cancelled": "任务已取消，可随时重新建立索引。",
    "internal_error": "发生未知错误；请重试并查看后端日志。",
}

_NON_RETRYABLE = {"unsupported_format", "parse_error"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hint_for(code: str) -> str:
    return ERROR_HINTS.get(code, ERROR_HINTS["internal_error"])


def enqueue(
    session: Session,
    *,
    file_id: uuid.UUID,
    embedding_model: str,
) -> IndexJob:
    """创建排队任务；同一文件已有活动任务时返回 409。"""
    active = repository.active_job(session, file_id)
    if active is not None:
        raise ConflictError(
            "该文件已有排队或运行中的索引任务",
            details={"job_id": str(active.id), "status": active.status},
        )
    job = repository.create_job(
        session, file_id=file_id, embedding_model=embedding_model
    )
    job.stage = STAGE_QUEUED
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ConflictError(
            "该文件已有排队或运行中的索引任务",
            details={"file_id": str(file_id)},
        ) from exc
    session.refresh(job)
    return job


def claim(session: Session, worker_id: str) -> IndexJob | None:
    """原子领取一个到期的 pending 任务。

    PostgreSQL：SELECT ... FOR UPDATE SKIP LOCKED，多个 worker 不会抢同一个；
    SQLite（仅测试）：条件 UPDATE + rowcount，同样保证只有一个成功。
    """
    now = _now()
    bind = session.get_bind()
    dialect = bind.dialect.name if bind is not None else ""
    base = _pending_statement(now)

    if dialect == "postgresql":
        job = session.scalars(
            base.limit(1).with_for_update(skip_locked=True)
        ).first()
        if job is None:
            return None
        _mark_running(job, worker_id, now)
        session.commit()
        session.refresh(job)
        return job

    candidate_id = session.scalar(base.with_only_columns(IndexJob.id).limit(1))
    if candidate_id is None:
        return None
    result = session.execute(
        update(IndexJob)
        .where(IndexJob.id == candidate_id, IndexJob.status == "pending")
        .values(**_lock_values(worker_id, now))
    )
    if result.rowcount != 1:
        session.rollback()
        return None
    session.commit()
    return repository.get_job(session, candidate_id)


def _pending_statement(now: datetime | None = None):
    """待领取任务查询；PostgreSQL 分支会再叠加 FOR UPDATE SKIP LOCKED。"""
    moment = now or _now()
    return (
        select(IndexJob)
        .where(
            IndexJob.status == "pending",
            IndexJob.next_run_at <= moment,
        )
        .order_by(IndexJob.created_at, IndexJob.id)
    )


def _lock_values(worker_id: str, now: datetime) -> dict:
    return {
        "status": "running",
        "locked_by": worker_id,
        "locked_at": now,
        "heartbeat_at": now,
        "started_at": func.coalesce(IndexJob.started_at, now),
        "attempts": func.coalesce(IndexJob.attempts, 0) + 1,
    }


def _mark_running(job: IndexJob, worker_id: str, now: datetime) -> None:
    job.status = "running"
    job.locked_by = worker_id
    job.locked_at = now
    job.heartbeat_at = now
    if job.started_at is None:
        job.started_at = now
    job.attempts = (job.attempts or 0) + 1


def mark_running_inline(session: Session, job: IndexJob) -> None:
    """非 worker 调用（测试/脚本）直接执行时，自己把任务置为 running。"""
    job.status = "running"
    if job.started_at is None:
        job.started_at = _now()
    job.heartbeat_at = _now()
    job.attempts = (job.attempts or 0) + 1
    session.flush()


def heartbeat(session: Session, job: IndexJob, worker_id: str | None = None) -> None:
    now = _now()
    if worker_id is not None:
        result = session.execute(
            update(IndexJob)
            .where(
                IndexJob.id == job.id,
                IndexJob.status == "running",
                IndexJob.locked_by == worker_id,
            )
            .values(heartbeat_at=now)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            session.rollback()
            raise ConflictError("任务租约已失效，无法续约")
        return
    job.heartbeat_at = now
    session.flush()


def set_stage(
    session: Session,
    job: IndexJob,
    stage: str,
    worker_id: str | None = None,
) -> None:
    """切换阶段并刷新心跳；提交后前端立即可见。"""
    now = _now()
    if worker_id is not None:
        result = session.execute(
            update(IndexJob)
            .where(
                IndexJob.id == job.id,
                IndexJob.status == "running",
                IndexJob.locked_by == worker_id,
            )
            .values(stage=stage, heartbeat_at=now)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            session.rollback()
            raise ConflictError("任务租约已失效，无法切换阶段")
        session.commit()
        session.refresh(job)
        return
    job.stage = stage
    job.heartbeat_at = now
    session.commit()


def update_progress(
    session: Session,
    job: IndexJob,
    *,
    worker_id: str | None = None,
    **fields: Any,
) -> None:
    now = _now()
    if worker_id is not None:
        values = {**fields, "heartbeat_at": now}
        result = session.execute(
            update(IndexJob)
            .where(
                IndexJob.id == job.id,
                IndexJob.status == "running",
                IndexJob.locked_by == worker_id,
            )
            .values(**values)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            session.rollback()
            raise ConflictError("任务租约已失效，无法更新进度")
        session.commit()
        session.refresh(job)
        return
    for key, value in fields.items():
        setattr(job, key, value)
    job.heartbeat_at = now
    session.commit()


def complete(session: Session, job: IndexJob) -> None:
    job.status = "completed"
    job.stage = STAGE_DONE
    job.completed_at = _now()
    job.locked_by = None
    job.locked_at = None
    job.error = None
    job.error_code = None
    job.retry_hint = None
    job.cancel_requested = False
    session.flush()


def fail(
    session: Session,
    job: IndexJob,
    *,
    code: str,
    message: str,
    retryable: bool | None = None,
) -> None:
    job.status = "failed"
    job.completed_at = _now()
    job.locked_by = None
    job.locked_at = None
    job.error = message[:4000]
    job.error_code = code
    job.retryable = (
        code not in _NON_RETRYABLE if retryable is None else retryable
    )
    job.retry_hint = _hint_for(code)
    session.flush()


def cancel(session: Session, job: IndexJob) -> None:
    """用户取消：不是失败，不写 error。"""
    job.status = "cancelled"
    job.completed_at = _now()
    job.locked_by = None
    job.locked_at = None
    job.error = None
    job.error_code = "cancelled"
    job.retryable = True
    job.retry_hint = _hint_for("cancelled")
    session.flush()


def request_cancel(session: Session, job: IndexJob) -> IndexJob:
    """pending 直接取消；running 置协作式取消标记，由 worker 检查点中止。"""
    if job.status == "pending":
        cancel(session, job)
    elif job.status == "running":
        job.cancel_requested = True
    else:
        raise ConflictError(
            "任务已结束，无法取消",
            details={"job_id": str(job.id), "status": job.status},
        )
    session.commit()
    session.refresh(job)
    return job


def retry(session: Session, job: IndexJob) -> IndexJob:
    """手动重试：只允许 failed / cancelled，重置为排队并清空失败信息。"""
    if job.status not in ("failed", "cancelled"):
        raise ConflictError(
            "只有失败或已取消的任务可以重试",
            details={"job_id": str(job.id), "status": job.status},
        )
    job.status = "pending"
    job.stage = STAGE_QUEUED
    job.attempts = 0
    job.next_run_at = _now()
    job.locked_by = None
    job.locked_at = None
    job.heartbeat_at = None
    job.cancel_requested = False
    job.completed_at = None
    job.error = None
    job.error_code = None
    job.retry_hint = None
    job.retryable = True
    session.commit()
    session.refresh(job)
    return job


def reap_stale(
    session: Session,
    *,
    stale_seconds: float,
    max_attempts: int,
    backoff_seconds: int,
) -> int:
    """回收心跳过期的 running 任务：未到上限则重排，否则标记 worker_lost。"""
    threshold = _now() - timedelta(seconds=max(0.0, stale_seconds))
    jobs = list(
        session.scalars(
            select(IndexJob).where(
                IndexJob.status == "running",
                (IndexJob.heartbeat_at.is_(None))
                | (IndexJob.heartbeat_at < threshold),
            )
        )
    )
    for job in jobs:
        if job.cancel_requested:
            cancel(session, job)
        elif (job.attempts or 0) < max_attempts:
            job.status = "pending"
            job.stage = STAGE_QUEUED
            job.locked_by = None
            job.locked_at = None
            job.heartbeat_at = None
            job.next_run_at = _now() + timedelta(seconds=backoff_seconds)
        else:
            fail(
                session,
                job,
                code="worker_lost",
                message="处理进程失联，任务已超过最大重试次数",
            )
    if jobs:
        session.commit()
    return len(jobs)


def recover_running(session: Session, *, max_attempts: int) -> int:
    """进程重启：所有 running 任务都不再拥有租约，按重试上限回收。"""
    jobs = list(
        session.scalars(select(IndexJob).where(IndexJob.status == "running"))
    )
    for job in jobs:
        if (job.attempts or 0) < max_attempts:
            job.status = "pending"
            job.stage = STAGE_QUEUED
            job.locked_by = None
            job.locked_at = None
            job.heartbeat_at = None
            job.next_run_at = _now()
        else:
            fail(
                session,
                job,
                code="worker_lost",
                message="应用重启，任务已超过最大重试次数",
            )
    if jobs:
        session.commit()
    return len(jobs)
