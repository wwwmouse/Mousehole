"""PostgreSQL 队列专项测试：SKIP LOCKED、并发领取、心跳回收、JSONB 画像。

仅在有 TEST_DATABASE_URL 时运行（conftest 会按 postgres marker 跳过）。
"""
from __future__ import annotations

import os
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator
from unittest import mock

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core import config as app_config
from app.infrastructure.database import models  # noqa: F401
from app.infrastructure.database.base import Base
from app.modules.file.models import File
from app.modules.file.profile_models import FileProfile
from app.modules.rag import queue
from app.modules.rag.models import IndexJob

pytestmark = pytest.mark.postgres

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _database_url() -> str:
    """与 test_postgres_migrations.py 相同的守卫：只允许一次性测试库。"""
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    parsed = make_url(url)
    if parsed.get_backend_name() != "postgresql":
        pytest.fail("TEST_DATABASE_URL must be a PostgreSQL URL")
    if parsed.database in (None, "", "postgres", "template0", "template1"):
        pytest.fail("TEST_DATABASE_URL must point at a dedicated test database")
    app_url = make_url(app_config.get_settings().database_url)
    if (parsed.host, parsed.port, parsed.database) == (
        app_url.host,
        app_url.port,
        app_url.database,
    ):
        pytest.fail("TEST_DATABASE_URL points at the application database")
    if parsed.host == "localhost":
        loopback = parsed.set(
            host="127.0.0.1"
        ).render_as_string(hide_password=False)
        probe = create_engine(
            loopback, poolclass=NullPool, connect_args={"timeout": 5}
        )
        try:
            with probe.connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception:  # noqa: BLE001 - 回退到用户给的 host
            return url
        finally:
            probe.dispose()
        return loopback
    return url


@contextmanager
def _patched_settings(url: str) -> Iterator[None]:
    """alembic/env.py 总是读 app.core.config，因此临时替换 settings。"""
    settings = app_config.get_settings().model_copy(
        update={"database_url": url}
    )
    with mock.patch.object(app_config, "get_settings", return_value=settings):
        yield


def _upgrade(url: str) -> None:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.config_file_name = None
    with _patched_settings(url):
        command.upgrade(config, "head")


def _drop_tables(engine: Engine) -> None:
    with engine.begin() as connection:
        for name in ["alembic_version", *Base.metadata.tables.keys()]:
            connection.execute(text(f'DROP TABLE IF EXISTS "{name}" CASCADE'))


@pytest.fixture(scope="module")
def engine():
    """把测试库重建到 head；模块结束时只断开连接，由迁移套件负责清理。"""
    url = _database_url()
    created = create_engine(url, poolclass=NullPool)
    try:
        with created.connect() as connection:
            connection.execute(text("SELECT 1"))
        _drop_tables(created)
        _upgrade(url)
        yield created
    finally:
        created.dispose()


@pytest.fixture()
def factory(engine):
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _create_file(session: Session, name: str) -> File:
    file_row = File(
        filename=name,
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


def _cleanup(session: Session, file_ids: list[uuid.UUID]) -> None:
    session.execute(delete(IndexJob).where(IndexJob.file_id.in_(file_ids)))
    session.execute(delete(FileProfile).where(FileProfile.file_id.in_(file_ids)))
    session.execute(delete(File).where(File.id.in_(file_ids)))
    session.commit()


def test_claim_skips_locked_rows_with_skip_locked(factory) -> None:
    """一个事务锁住最早任务时，另一个 worker 必须跳过它领取下一条。"""
    with factory() as session:
        first_file = _create_file(session, "first.txt")
        second_file = _create_file(session, "second.txt")
        first = queue.enqueue(
            session, file_id=first_file.id, embedding_model="fake"
        )
        second = queue.enqueue(
            session, file_id=second_file.id, embedding_model="fake"
        )
        first_id, second_id = first.id, second.id
        file_ids = [first_file.id, second_file.id]

    try:
        with factory() as holder:
            # 模拟另一个 worker 正在处理 first：持有行锁但尚未提交。
            locked = holder.scalars(
                select(IndexJob)
                .where(IndexJob.id == first_id)
                .with_for_update()
            ).one()
            assert locked.id == first_id

            with factory() as claimer:
                claimed = queue.claim(claimer, "worker-b")
                assert claimed is not None
                assert claimed.id == second_id
            holder.rollback()

        with factory() as final:
            claimed = queue.claim(final, "worker-c")
            assert claimed is not None
            assert claimed.id == first_id
    finally:
        with factory() as session:
            _cleanup(session, file_ids)


def test_two_workers_do_not_claim_same_job(factory) -> None:
    with factory() as session:
        files = [_create_file(session, f"w{i}.txt") for i in range(2)]
        jobs = [
            queue.enqueue(
                session, file_id=file_row.id, embedding_model="fake"
            )
            for file_row in files
        ]
        job_ids = {job.id for job in jobs}
        file_ids = [file_row.id for file_row in files]

    try:
        with factory() as session_a, factory() as session_b:
            claimed_a = queue.claim(session_a, "worker-a")
            claimed_b = queue.claim(session_b, "worker-b")
            assert claimed_a is not None and claimed_b is not None
            assert claimed_a.id != claimed_b.id
            assert {claimed_a.id, claimed_b.id} == job_ids
    finally:
        with factory() as session:
            _cleanup(session, file_ids)


def test_reap_stale_requeues_and_respects_backoff(factory) -> None:
    with factory() as session:
        file_row = _create_file(session, "reap.txt")
        job = queue.enqueue(
            session, file_id=file_row.id, embedding_model="fake"
        )
        file_id = file_row.id
        job_id = job.id

    try:
        with factory() as session:
            claimed = queue.claim(session, "worker-a")
            assert claimed is not None
            claimed.heartbeat_at = datetime.now(timezone.utc) - timedelta(
                minutes=10
            )
            session.commit()

        with factory() as session:
            reaped = queue.reap_stale(
                session,
                stale_seconds=60,
                max_attempts=3,
                backoff_seconds=30,
            )
            assert reaped == 1
            job = session.get(IndexJob, job_id)
            assert job is not None
            assert job.status == "pending"
            assert job.locked_by is None
            assert job.next_run_at is not None

        # 退避窗口内不可领取；窗口过去后可以继续。
        with factory() as session:
            assert queue.claim(session, "worker-b") is None
            job = session.get(IndexJob, job_id)
            assert job is not None
            job.next_run_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            session.commit()
        with factory() as session:
            claimed = queue.claim(session, "worker-b")
            assert claimed is not None
            assert claimed.id == job_id
    finally:
        with factory() as session:
            _cleanup(session, [file_id])


def test_file_profile_keywords_is_jsonb(factory) -> None:
    """迁移与 ORM 的 JSON 变体必须一致：PostgreSQL 上是 jsonb。"""
    with factory() as session:
        file_row = _create_file(session, "profile.txt")
        session.add(
            FileProfile(
                file_id=file_row.id,
                doc_type="report",
                keywords=["知识库", "RAG"],
            )
        )
        session.commit()
        file_id = file_row.id

    try:
        with factory() as session:
            column_type = session.scalar(
                text(
                    "SELECT pg_typeof(keywords)::text FROM file_profiles "
                    "WHERE file_id = :file_id"
                ),
                {"file_id": file_id},
            )
            assert column_type == "jsonb"
            profile = session.get(FileProfile, file_id)
            assert profile is not None
            assert profile.keywords == ["知识库", "RAG"]
    finally:
        with factory() as session:
            _cleanup(session, [file_id])
