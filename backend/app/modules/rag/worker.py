# 模块职责：知识库索引 worker：从队列领取任务并执行，另带失联回收。
# 对外函数：
# - start_workers(count=None)：在应用 lifespan 中启动 N 个 worker + 1 个回收协程。
# - stop_workers()：取消并等待全部协程退出。
# 说明：
# - 领取/心跳/回收语义都在 rag/queue.py；这里只负责生命周期与并发；
# - 同步流水线放到线程里跑（asyncio.to_thread），不阻塞事件循环；
# - 单进程内 N 个 worker 并发；多进程/多副本同样安全（SKIP LOCKED）。
from __future__ import annotations

import asyncio
import logging
import os
import uuid

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.infrastructure.database.session import get_session_factory
from app.modules.rag import queue
from app.modules.rag import service as rag_service

logger = logging.getLogger("mousehole.rag")

_workers: list[asyncio.Task] = []
_reaper: asyncio.Task | None = None
_stop: asyncio.Event | None = None
_REAPER_INTERVAL_SECONDS = 30.0


def _claim(factory: sessionmaker[Session], worker_id: str) -> uuid.UUID | None:
    with factory() as session:
        job = queue.claim(session, worker_id)
        return job.id if job is not None else None


def _reap(factory: sessionmaker[Session]) -> int:
    settings = get_settings()
    with factory() as session:
        return queue.reap_stale(
            session,
            stale_seconds=settings.rag_job_stale_seconds,
            max_attempts=settings.rag_job_max_attempts,
            backoff_seconds=settings.rag_job_retry_backoff_seconds,
        )


async def _wait(stop: asyncio.Event, timeout: float) -> bool:
    """等待 stop 或超时；返回 True 表示需要退出。"""
    try:
        await asyncio.wait_for(stop.wait(), timeout=timeout)
        return True
    except (asyncio.TimeoutError, TimeoutError):
        return False


async def _loop(
    worker_id: str, factory: sessionmaker[Session]
) -> None:
    settings = get_settings()
    while _stop is not None and not _stop.is_set():
        try:
            job_id = await asyncio.to_thread(_claim, factory, worker_id)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - 瞬时数据库异常不能导致 worker 退出
            logger.exception("knowledge worker %s failed to claim job", worker_id)
            if await _wait(_stop, settings.rag_worker_poll_seconds):
                return
            continue
        if job_id is None:
            if await _wait(_stop, settings.rag_worker_poll_seconds):
                return
            continue
        try:
            await asyncio.to_thread(
                rag_service.run_job,
                job_id,
                worker_id=worker_id,
                session_factory=factory,
            )
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - worker 不能因单个任务崩溃
            logger.exception(
                "knowledge worker %s crashed on job %s", worker_id, job_id
            )


async def _reaper_loop(factory: sessionmaker[Session]) -> None:
    while _stop is not None and not _stop.is_set():
        try:
            await asyncio.to_thread(_reap, factory)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - 回收失败不影响 worker
            logger.exception("knowledge job reaper failed")
        if await _wait(_stop, _REAPER_INTERVAL_SECONDS):
            return


def start_workers(count: int | None = None) -> None:
    """启动 worker；重复调用幂等（已启动则忽略）。"""
    global _stop, _reaper
    if _workers:
        return
    settings = get_settings()
    factory = get_session_factory()
    _stop = asyncio.Event()
    total = max(1, count or settings.rag_worker_count)
    for index in range(total):
        worker_id = f"{os.getpid()}-{index}"
        _workers.append(
            asyncio.create_task(_loop(worker_id, factory))
        )
    _reaper = asyncio.create_task(_reaper_loop(factory))
    logger.info("knowledge workers started: %s", total)


async def stop_workers() -> None:
    global _stop, _reaper
    if _stop is not None:
        _stop.set()
    pending: list[asyncio.Task] = [*_workers]
    if _reaper is not None:
        pending.append(_reaper)
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
    _workers.clear()
    _reaper = None
    _stop = None
