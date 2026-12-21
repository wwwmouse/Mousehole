"""v0.8.2: async event-loop non-blocking & HTTP connection pooling regression tests."""

from __future__ import annotations

import asyncio
import hashlib
import time
import uuid

import httpx
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_db_factory
from app.core.config import clear_settings_cache
from app.infrastructure.database.session import get_db
from app.main import create_app
from app.modules.conversation import tools as chat_tools
from app.modules.document import service as document_service
from app.modules.execution import service as execution_service
from app.modules.execution.pipeline import run_execution
from app.modules.file import storage as storage_module
from app.modules.file.models import File, TaskFileOverride
from app.modules.model import adapters as model_adapters
from app.modules.model import service as model_service
from app.modules.rag import repository as rag_repository
from app.modules.rag import service as rag_service
from app.modules.task.models import Task


def _build_test_app(session_factory: sessionmaker[Session], test_storage_root, monkeypatch):
    monkeypatch.setattr(
        storage_module, "_storage", storage_module.LocalFileStorage(test_storage_root)
    )
    app = create_app()

    def override_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_db_factory] = lambda: session_factory
    return app


def _seed_task_with_indexed_file(session: Session, workspace) -> tuple[uuid.UUID, uuid.UUID]:
    file_row = File(
        filename="manual.md",
        storage_key=f"objects/test/{uuid.uuid4().hex}.md",
        file_type="md",
        mime_type="text/markdown",
        size=128,
        content_hash=uuid.uuid4().hex * 2,
    )
    task = Task(workspace_id=workspace.id, title="Async RAG non-blocking task")
    session.add_all([file_row, task])
    session.flush()
    session.add(
        TaskFileOverride(task_id=task.id, file_id=file_row.id, action="include")
    )
    text = "系统并发架构与 RAG 检索说明文档。"
    chunk = rag_repository.add_chunk(
        session,
        file_id=file_row.id,
        chunk_index=0,
        page_start=1,
        page_end=1,
        text=text,
        char_count=len(text),
        content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )
    rag_repository.add_embedding(
        session, chunk_id=chunk.id, model="bge-m3", vector=[1.0, 0.0, 0.0]
    )
    session.commit()
    return task.id, file_row.id


def test_chat_rag_retrieval_does_not_block_event_loop(
    session_factory: sessionmaker[Session],
    db_session: Session,
    workspace,
    test_storage_root,
    monkeypatch,
) -> None:
    monkeypatch.setenv("RAG_MIN_CHUNKS", "1")
    clear_settings_cache()
    task_id, _ = _seed_task_with_indexed_file(db_session, workspace)

    def _slow_build_chat_context(session, file_ids, query, **kwargs):
        from app.modules.conversation.chat_context import ChatFileContext

        time.sleep(0.45)
        return ChatFileContext(
            text="[S1] manual.md 第 1 页\n系统并发架构与 RAG 检索说明文档。",
            files=[],
            citations=[],
            kind="rag",
        )

    async def _fake_stream(provider, model, messages, **kwargs):
        yield {"type": "delta", "text": "已基于检索结果作答。"}

    monkeypatch.setattr(rag_service, "build_chat_context", _slow_build_chat_context)
    monkeypatch.setattr(
        model_service, "resolve_model", lambda *a, **k: ("deepseek", "deepseek-flash", {})
    )
    monkeypatch.setattr(model_service, "stream_chat", _fake_stream)

    app = _build_test_app(session_factory, test_storage_root, monkeypatch)

    async def _run() -> list[float]:
        latencies_ms: list[float] = []
        done = asyncio.Event()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            async def _probe_health() -> None:
                while not done.is_set():
                    t0 = time.perf_counter()
                    resp = await client.get("/api/v1/health")
                    assert resp.status_code == 200
                    latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                    await asyncio.sleep(0.025)

            probe = asyncio.create_task(_probe_health())
            try:
                async with client.stream(
                    "POST",
                    f"/api/v1/tasks/{task_id}/messages",
                    json={"content": "说明系统并发架构", "mode": "chat"},
                ) as response:
                    assert response.status_code == 200
                    body = await response.aread()
                    assert "已基于检索结果作答" in body.decode("utf-8")
            finally:
                done.set()
                await probe
        return latencies_ms

    latencies = asyncio.run(_run())
    assert len(latencies) >= 6, f"expected concurrent health probes, got {len(latencies)}"
    assert max(latencies) < 100.0, f"event loop blocked during Chat RAG: max={max(latencies):.1f}ms"


def test_execution_rag_retrieval_does_not_block_event_loop(
    session_factory: sessionmaker[Session],
    db_session: Session,
    workspace,
    test_storage_root,
    monkeypatch,
) -> None:
    task_id, _ = _seed_task_with_indexed_file(db_session, workspace)
    monkeypatch.setattr(
        model_service, "resolve_model", lambda *a, **k: ("deepseek", "deepseek-flash", {})
    )
    task_row = db_session.get(Task, task_id)
    assert task_row is not None
    execution = execution_service.start_execution(db_session, task_row)
    execution_id = execution.id

    def _slow_execution_context(session, task, **kwargs):
        from app.modules.conversation.chat_context import ChatFileContext

        time.sleep(0.45)
        return ChatFileContext(
            text="[S1] manual.md 第 1 页\n执行检索上下文。",
            files=[],
            citations=[],
            kind="rag",
        )

    async def _fake_stream(provider, model, messages, **kwargs):
        yield {"type": "delta", "text": "# 执行报告\n\n完成。"}

    monkeypatch.setattr(rag_service, "build_execution_context", _slow_execution_context)
    app = _build_test_app(session_factory, test_storage_root, monkeypatch)

    async def _run() -> list[float]:
        latencies_ms: list[float] = []
        done = asyncio.Event()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            async def _probe_health() -> None:
                while not done.is_set():
                    t0 = time.perf_counter()
                    resp = await client.get("/api/v1/health")
                    assert resp.status_code == 200
                    latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                    await asyncio.sleep(0.025)

            probe = asyncio.create_task(_probe_health())
            try:
                await run_execution(
                    execution_id,
                    session_factory=session_factory,
                    model_stream=_fake_stream,
                )
            finally:
                done.set()
                await probe
        return latencies_ms

    latencies = asyncio.run(_run())
    assert len(latencies) >= 6
    assert max(latencies) < 100.0, f"event loop blocked during Execution RAG: max={max(latencies):.1f}ms"


def test_read_task_file_tool_does_not_block_event_loop(
    db_session: Session,
    workspace,
    test_storage_root,
    monkeypatch,
) -> None:
    storage = storage_module.LocalFileStorage(test_storage_root)
    monkeypatch.setattr(storage_module, "_storage", storage)
    key, digest, size = storage.save(b"raw payload", ".md")

    file_row = File(
        filename="heavy.md",
        storage_key=key,
        file_type="md",
        mime_type="text/markdown",
        size=size,
        content_hash=digest,
    )
    task = Task(workspace_id=workspace.id, title="Tool non-blocking")
    db_session.add_all([file_row, task])
    db_session.flush()
    db_session.add(TaskFileOverride(task_id=task.id, file_id=file_row.id, action="include"))
    db_session.commit()

    def _slow_extract(file_type: str, data: bytes) -> str:
        time.sleep(0.4)
        return "解析完成的文本内容"

    monkeypatch.setattr(document_service, "extract_text", _slow_extract)

    async def _run() -> tuple[dict, list[float]]:
        gaps_ms: list[float] = []
        done = asyncio.Event()

        async def _ticker() -> None:
            last = time.perf_counter()
            while not done.is_set():
                await asyncio.sleep(0.025)
                now = time.perf_counter()
                gaps_ms.append((now - last) * 1000.0)
                last = now

        ticker = asyncio.create_task(_ticker())
        try:
            result = await chat_tools.execute_tool(
                db_session, task, "read_task_file", {"filename": "heavy.md"}
            )
        finally:
            done.set()
            await ticker
        return result, gaps_ms

    result, gaps = asyncio.run(_run())
    assert result["ok"] is True
    assert "解析完成的文本内容" in result["content"]
    assert len(gaps) >= 6
    assert max(gaps) < 120.0, f"event loop blocked during read_task_file: max gap={max(gaps):.1f}ms"


def test_model_adapter_reuses_and_closes_http_client() -> None:
    async def _run() -> None:
        c1 = model_adapters.get_http_client()
        c2 = model_adapters.get_http_client()
        assert c1 is c2
        assert not c1.is_closed

        await model_adapters.aclose_http_client()
        assert c1.is_closed

        c3 = model_adapters.get_http_client()
        assert c3 is not c1
        assert not c3.is_closed
        await model_adapters.aclose_http_client()
        assert c3.is_closed

    asyncio.run(_run())


def test_embedding_client_pools_default_client_and_isolates_transport() -> None:
    from app.modules.rag import embeddings as rag_embeddings

    rag_embeddings.close_shared_client()
    try:
        c1 = rag_embeddings.EmbeddingClient()
        c2 = rag_embeddings.EmbeddingClient()
        assert c1._client is c2._client
        c1.close()
        assert not c2._client.is_closed

        custom_transport = httpx.MockTransport(
            lambda req: httpx.Response(200, json={"embeddings": [[0.1, 0.2]]})
        )
        c_custom = rag_embeddings.EmbeddingClient(transport=custom_transport)
        assert c_custom._client is not c2._client
        assert c_custom.embed_texts(["hi"]) == [[0.1, 0.2]]
        c_custom.close()
        assert c_custom._client.is_closed
        assert not c2._client.is_closed

        shared = c2._client
        rag_embeddings.close_shared_client()
        assert shared.is_closed
    finally:
        rag_embeddings.close_shared_client()
