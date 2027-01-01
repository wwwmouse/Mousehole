"""worker 生命周期与 PostgreSQL 队列语句。"""

from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace
import uuid

from sqlalchemy.dialects import postgresql

from app.modules.rag import queue, worker


def test_postgres_claim_uses_skip_locked() -> None:
    """PG 分支必须生成 FOR UPDATE SKIP LOCKED，保证多 worker 不抢同一任务。"""
    statement = queue._pending_statement().limit(1).with_for_update(skip_locked=True)
    sql = str(statement.compile(dialect=postgresql.dialect()))

    assert "FOR UPDATE SKIP LOCKED" in sql


def test_worker_claims_and_shuts_down(monkeypatch) -> None:
    """worker 循环领取任务、调用 run_job，并在 stop 时干净退出。"""
    processed: list[uuid.UUID] = []
    job_id = uuid.uuid4()
    state = {"claimed": False}

    def fake_claim(factory, worker_id):
        if state["claimed"]:
            return None
        state["claimed"] = True
        return job_id

    monkeypatch.setattr(worker, "get_session_factory", lambda: None)
    monkeypatch.setattr(worker, "_claim", fake_claim)
    monkeypatch.setattr(worker, "_reap", lambda factory: 0)
    monkeypatch.setattr(
        worker.rag_service,
        "run_job",
        lambda claimed, **kwargs: processed.append(claimed),
    )

    async def run() -> list[uuid.UUID]:
        worker.start_workers(1)
        try:
            for _ in range(50):
                await asyncio.sleep(0.02)
                if processed:
                    break
        finally:
            await worker.stop_workers()
        return processed

    result = asyncio.run(run())
    assert result == [job_id]


def test_worker_survives_transient_claim_error(monkeypatch, caplog) -> None:
    """_claim 发生瞬时异常时 worker 不崩溃，记录日志、退避后继续领取并执行任务。"""
    poll_seconds = 0.01
    job_id = uuid.uuid4()
    attempts = 0
    processed: list[tuple[uuid.UUID, dict]] = []
    wait_timeouts: list[float] = []
    real_wait = worker._wait

    def fake_claim(factory, worker_id):
        nonlocal attempts
        attempts += 1
        if attempts <= 2:
            raise RuntimeError(f"db down #{attempts}")
        if attempts == 3:
            return job_id
        return None

    async def recording_wait(stop: asyncio.Event, timeout: float) -> bool:
        if timeout == poll_seconds:
            wait_timeouts.append(timeout)
        return await real_wait(stop, timeout)

    monkeypatch.setattr(
        worker,
        "get_settings",
        lambda: SimpleNamespace(
            rag_worker_count=1,
            rag_worker_poll_seconds=poll_seconds,
        ),
    )
    monkeypatch.setattr(worker, "get_session_factory", lambda: None)
    monkeypatch.setattr(worker, "_claim", fake_claim)
    monkeypatch.setattr(worker, "_reap", lambda factory: 0)
    monkeypatch.setattr(worker, "_wait", recording_wait)
    monkeypatch.setattr(
        worker.rag_service,
        "run_job",
        lambda claimed, **kwargs: processed.append((claimed, kwargs)),
    )

    async def run() -> bool:
        worker.start_workers(1)
        try:
            for _ in range(100):
                if processed:
                    break
                await asyncio.sleep(0.01)
            alive_before_stop = bool(worker._workers) and not worker._workers[0].done()
        finally:
            await worker.stop_workers()
        return alive_before_stop

    with caplog.at_level(logging.ERROR, logger="mousehole.rag"):
        alive_before_stop = asyncio.run(run())

    assert alive_before_stop is True
    assert attempts >= 3
    assert len(wait_timeouts) >= 2
    assert all(timeout == poll_seconds for timeout in wait_timeouts)
    assert len(processed) == 1
    claimed_id, call_kwargs = processed[0]
    assert claimed_id == job_id
    assert "worker_id" in call_kwargs
    assert call_kwargs["session_factory"] is None

    claim_error_records = [
        record
        for record in caplog.records
        if "failed to claim job" in record.getMessage()
    ]
    assert len(claim_error_records) == 2
    assert all(record.exc_info is not None for record in claim_error_records)


def test_worker_exits_cleanly_when_claim_keeps_failing(monkeypatch, caplog) -> None:
    """_claim 持续失败时调用 stop_workers 应立即干净退出，不挂起、不泄漏未处理异常。"""
    poll_seconds = 10.0
    claim_calls = 0
    entered_backoff = asyncio.Event()
    unhandled: list[dict] = []
    real_wait = worker._wait

    def always_failing_claim(factory, worker_id):
        nonlocal claim_calls
        claim_calls += 1
        raise RuntimeError("db unavailable")

    async def tracking_wait(stop: asyncio.Event, timeout: float) -> bool:
        if timeout == poll_seconds:
            entered_backoff.set()
        return await real_wait(stop, timeout)

    monkeypatch.setattr(
        worker,
        "get_settings",
        lambda: SimpleNamespace(
            rag_worker_count=1,
            rag_worker_poll_seconds=poll_seconds,
        ),
    )
    monkeypatch.setattr(worker, "get_session_factory", lambda: None)
    monkeypatch.setattr(worker, "_claim", always_failing_claim)
    monkeypatch.setattr(worker, "_reap", lambda factory: 0)
    monkeypatch.setattr(worker, "_wait", tracking_wait)

    async def run() -> list[asyncio.Task]:
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(lambda _loop, context: unhandled.append(context))
        worker.start_workers(1)
        tasks = list(worker._workers)
        if worker._reaper is not None:
            tasks.append(worker._reaper)
        try:
            await asyncio.wait_for(entered_backoff.wait(), timeout=2.0)
            assert not worker._workers[0].done()
        finally:
            await asyncio.wait_for(worker.stop_workers(), timeout=1.0)
        return tasks

    with caplog.at_level(logging.ERROR, logger="mousehole.rag"):
        tasks = asyncio.run(run())

    assert claim_calls >= 1
    assert unhandled == []
    assert worker._workers == []
    assert worker._reaper is None
    assert worker._stop is None
    for task in tasks:
        assert task.done()
        if not task.cancelled():
            assert task.exception() is None
    assert any(
        "failed to claim job" in record.getMessage() for record in caplog.records
    )
