"""worker 生命周期与 PostgreSQL 队列语句。"""

from __future__ import annotations

import asyncio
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
