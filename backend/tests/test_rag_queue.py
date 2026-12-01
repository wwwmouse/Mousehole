"""知识库队列：领取、心跳、取消、重试、失联回收。"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.orm import Session

from app.modules.file.models import File
from app.modules.rag import queue, repository
from app.modules.rag.models import IndexJob
from app.shared.exceptions import ConflictError


def _file(session: Session) -> File:
    file_row = File(
        filename=f"{uuid.uuid4().hex}.txt",
        storage_key=f"objects/test/{uuid.uuid4().hex}.txt",
        file_type="txt",
        mime_type="text/plain",
        size=10,
        content_hash=uuid.uuid4().hex * 2,
    )
    session.add(file_row)
    session.commit()
    session.refresh(file_row)
    return file_row


def _enqueue(session: Session, file_row: File) -> IndexJob:
    job = queue.enqueue(
        session, file_id=file_row.id, embedding_model="fake-embed"
    )
    session.commit()
    return job


def test_enqueue_and_claim_flow(db_session: Session) -> None:
    job = _enqueue(db_session, _file(db_session))
    assert job.status == "pending"
    assert job.stage == "queued"

    claimed = queue.claim(db_session, "worker-1")
    assert claimed is not None
    assert claimed.id == job.id
    assert claimed.status == "running"
    assert claimed.locked_by == "worker-1"
    assert claimed.attempts == 1
    assert claimed.started_at is not None
    assert "worker-1" not in (None,)

    # 只有一个任务：第二个 worker 领不到。
    assert queue.claim(db_session, "worker-2") is None

    queue.complete(db_session, claimed)
    db_session.commit()
    db_session.refresh(claimed)
    assert claimed.status == "completed"
    assert claimed.stage == "done"
    assert claimed.locked_by is None


def test_second_active_job_is_rejected(db_session: Session) -> None:
    file_row = _file(db_session)
    _enqueue(db_session, file_row)
    with pytest.raises(ConflictError):
        queue.enqueue(
            db_session, file_id=file_row.id, embedding_model="fake-embed"
        )


def test_claim_respects_backoff_window(db_session: Session) -> None:
    job = _enqueue(db_session, _file(db_session))
    job.next_run_at = datetime.now(timezone.utc) + timedelta(hours=1)
    db_session.commit()

    assert queue.claim(db_session, "worker-1") is None

    job.next_run_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()
    assert queue.claim(db_session, "worker-1") is not None


def test_cancel_pending_then_retry(db_session: Session) -> None:
    job = _enqueue(db_session, _file(db_session))

    cancelled = queue.request_cancel(db_session, job)
    assert cancelled.status == "cancelled"
    assert cancelled.error_code == "cancelled"
    assert cancelled.retry_hint

    with pytest.raises(ConflictError):
        queue.request_cancel(db_session, cancelled)

    retried = queue.retry(db_session, cancelled)
    assert retried.status == "pending"
    assert retried.stage == "queued"
    assert retried.attempts == 0
    assert retried.error_code is None


def test_cancel_running_sets_cooperative_flag(db_session: Session) -> None:
    job = _enqueue(db_session, _file(db_session))
    claimed = queue.claim(db_session, "worker-1")
    assert claimed is not None

    cancelled = queue.request_cancel(db_session, claimed)
    assert cancelled.status == "running"
    assert cancelled.cancel_requested is True


def test_failure_code_and_retry_hint(db_session: Session) -> None:
    job = _enqueue(db_session, _file(db_session))
    claimed = queue.claim(db_session, "worker-1")
    assert claimed is not None

    queue.fail(
        db_session, claimed, code="embedding_failed", message="embedding down"
    )
    db_session.refresh(claimed)
    assert claimed.status == "failed"
    assert claimed.error_code == "embedding_failed"
    assert claimed.retryable is True
    assert "Embedding" in (claimed.retry_hint or "")

    permanent = _enqueue(db_session, _file(db_session))
    claimed_permanent = queue.claim(db_session, "worker-1")
    assert claimed_permanent is not None
    queue.fail(
        db_session,
        claimed_permanent,
        code="unsupported_format",
        message="legacy",
    )
    db_session.refresh(claimed_permanent)
    assert claimed_permanent.retryable is False
    assert permanent.id == claimed_permanent.id


def test_reap_stale_requeues_then_fails(db_session: Session) -> None:
    first = _enqueue(db_session, _file(db_session))
    claimed = queue.claim(db_session, "worker-1")
    assert claimed is not None
    claimed.heartbeat_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    db_session.commit()

    reaped = queue.reap_stale(
        db_session,
        stale_seconds=60,
        max_attempts=3,
        backoff_seconds=30,
    )
    assert reaped == 1
    db_session.refresh(claimed)
    assert claimed.status == "pending"
    assert claimed.locked_by is None
    # SQLite 存的是 naive UTC；PostgreSQL 是 aware，这里统一到 naive 再比较。
    next_run = claimed.next_run_at
    assert next_run is not None
    if next_run.tzinfo is not None:
        next_run = next_run.astimezone(timezone.utc).replace(tzinfo=None)
    assert next_run > datetime.now(timezone.utc).replace(tzinfo=None)

    # 退避窗口内不领取；把 next_run_at 拨回过去后再领取。
    assert queue.claim(db_session, "worker-1") is None
    claimed.next_run_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()

    # 超过最大重试次数：标记 worker_lost。
    second = queue.claim(db_session, "worker-1")
    assert second is not None
    second.attempts = 3
    second.heartbeat_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    db_session.commit()

    queue.reap_stale(
        db_session,
        stale_seconds=60,
        max_attempts=3,
        backoff_seconds=30,
    )
    db_session.refresh(second)
    assert second.status == "failed"
    assert second.error_code == "worker_lost"
    assert first.id == second.id


def test_recover_running_on_restart(db_session: Session) -> None:
    job = _enqueue(db_session, _file(db_session))
    claimed = queue.claim(db_session, "worker-1")
    assert claimed is not None

    recovered = queue.recover_running(db_session, max_attempts=3)
    assert recovered == 1
    db_session.refresh(claimed)
    assert claimed.status == "pending"
    assert claimed.attempts == 1

    claimed = queue.claim(db_session, "worker-2")
    assert claimed is not None
    claimed.attempts = 3
    db_session.commit()
    queue.recover_running(db_session, max_attempts=3)
    db_session.refresh(claimed)
    assert claimed.status == "failed"
    assert claimed.error_code == "worker_lost"
    assert job.id == claimed.id
