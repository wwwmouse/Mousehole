"""知识库任务 API 与执行收尾：创建/取消/重试/失败清理/HITL 保留。"""

from __future__ import annotations

import hashlib
import io
import uuid
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.modules.file.models import File
from app.modules.ocr import repository as ocr_repository
from app.modules.rag import repository as rag_repository
from app.modules.rag.models import FileChunk, IndexJob
from app.modules.rag.service import run_job
from app.shared.exceptions import ProviderError


class FakeEmbeddingClient:
    def __init__(self, model: str = "fake-embed") -> None:
        self.config = SimpleNamespace(model=model)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(text) % 7), 1.0] for text in texts]

    def close(self) -> None:
        pass


class FailingEmbeddingClient:
    config = SimpleNamespace(model="fake-embed")

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        raise ProviderError("embedding 服务不可用")


def _upload_text(client: TestClient, content: str = "# 标题\n\n正文内容。") -> str:
    uploaded = client.post(
        "/api/v1/files",
        files={"file": ("notes.md", content.encode("utf-8"), "text/markdown")},
    )
    assert uploaded.status_code == 201, uploaded.text
    return uploaded.json()["id"]


def _file_with_pages(session: Session) -> File:
    file_row = File(
        filename="manual.pdf",
        storage_key=f"objects/test/{uuid.uuid4().hex}.pdf",
        file_type="pdf",
        mime_type="application/pdf",
        size=100,
        content_hash=uuid.uuid4().hex * 2,
    )
    session.add(file_row)
    session.flush()
    ocr_repository.add_page(
        session,
        file_id=file_row.id,
        page_no=1,
        text="# 培养方案\n\n课程与学分要求。",
        text_source="native",
    )
    session.commit()
    session.refresh(file_row)
    return file_row


def _manual_chunk(session: Session, file_row: File) -> FileChunk:
    text = "Q: 学制几年？\nA: 四年。"
    chunk = rag_repository.add_chunk(
        session,
        file_id=file_row.id,
        chunk_index=1_000_000,
        page_start=1,
        page_end=1,
        text=text,
        char_count=len(text),
        content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        heading_path="培养方案",
        block_type="paragraph",
        chunk_kind="qa",
        is_manual=True,
    )
    session.commit()
    return chunk


def test_create_and_query_job(client: TestClient) -> None:
    file_id = _upload_text(client)
    created = client.post(f"/api/v1/files/{file_id}/index")
    assert created.status_code == 202, created.text
    body = created.json()
    assert body["status"] == "pending"
    assert body["stage"] == "queued"
    assert body["attempts"] == 0

    latest = client.get(f"/api/v1/files/{file_id}/index").json()
    assert latest["id"] == body["id"]
    assert latest["stage"] == "queued"

    active = client.get("/api/v1/knowledge/jobs/active").json()
    assert [item["id"] for item in active] == [body["id"]]


def test_duplicate_active_job_returns_conflict(client: TestClient) -> None:
    file_id = _upload_text(client)
    assert client.post(f"/api/v1/files/{file_id}/index").status_code == 202
    duplicate = client.post(f"/api/v1/files/{file_id}/index")
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "conflict"


def test_cancel_then_retry(client: TestClient) -> None:
    file_id = _upload_text(client)
    client.post(f"/api/v1/files/{file_id}/index")

    cancelled = client.post(f"/api/v1/files/{file_id}/index/cancel")
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["error_code"] == "cancelled"
    assert cancelled.json()["retry_hint"]

    again = client.post(f"/api/v1/files/{file_id}/index/cancel")
    assert again.status_code == 409

    retried = client.post(f"/api/v1/files/{file_id}/index/retry")
    assert retried.status_code == 200
    assert retried.json()["status"] == "pending"
    assert retried.json()["attempts"] == 0

    # pending 任务不能重试（只有 failed/cancelled 可以）。
    assert client.post(f"/api/v1/files/{file_id}/index/retry").status_code == 409


def test_office_file_can_be_queued_without_pages(client: TestClient) -> None:
    from docx import Document

    document = Document()
    document.add_heading("手册", level=1)
    document.add_paragraph("正文")
    buffer = io.BytesIO()
    document.save(buffer)

    uploaded = client.post(
        "/api/v1/files",
        files={
            "file": (
                "manual.docx",
                buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert uploaded.status_code == 201
    file_id = uploaded.json()["id"]

    created = client.post(f"/api/v1/files/{file_id}/index")
    assert created.status_code == 202, created.text
    assert created.json()["status"] == "pending"


def test_text_file_indexes_without_page_preparation(
    client: TestClient,
    db_session: Session,
    session_factory: sessionmaker[Session],
) -> None:
    file_id = _upload_text(client, "# 标题\n\n正文内容。" * 3)
    job = client.post(f"/api/v1/files/{file_id}/index").json()

    run_job(
        uuid.UUID(job["id"]),
        client=FakeEmbeddingClient(),
        session_factory=session_factory,
    )

    completed = client.get(f"/api/v1/files/{file_id}/index").json()
    assert completed["status"] == "completed"
    assert completed["stage"] == "done"
    assert completed["total_chunks"] >= 1
    assert completed["processed_chunks"] == completed["total_chunks"]

    db_session.expire_all()
    chunks = rag_repository.list_chunks(db_session, uuid.UUID(file_id))
    assert chunks
    assert all(chunk.chunk_kind == "auto" for chunk in chunks)
    assert chunks[0].heading_path == "标题"


def test_edited_auto_chunk_survives_reindex_without_index_conflict(
    client: TestClient,
    db_session: Session,
    session_factory: sessionmaker[Session],
    monkeypatch,
) -> None:
    """编辑自动切片后重索引：不能与重建的 0..N-1 编号冲突。"""
    from app.modules.rag import chunk_service

    monkeypatch.setattr(chunk_service, "EmbeddingClient", FakeEmbeddingClient)
    file_row = _file_with_pages(db_session)
    first_job = rag_repository.create_job(
        db_session, file_id=file_row.id, embedding_model="fake-embed"
    )
    db_session.commit()
    run_job(
        first_job.id,
        client=FakeEmbeddingClient(),
        session_factory=session_factory,
    )
    db_session.expire_all()
    auto = rag_repository.list_chunks(db_session, file_row.id)
    assert len(auto) == 1
    assert auto[0].chunk_index < rag_repository.MANUAL_INDEX_BASE

    edited = client.patch(
        f"/api/v1/files/{file_row.id}/chunks/{auto[0].id}",
        json={"text": "人工修正后的切片内容"},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["is_manual"] is True
    assert edited.json()["chunk_index"] >= rag_repository.MANUAL_INDEX_BASE

    # 重索引：自动切片重建为 0..N-1，人工切片保留在 1,000,000+。
    second_job = rag_repository.create_job(
        db_session, file_id=file_row.id, embedding_model="fake-embed"
    )
    db_session.commit()
    run_job(
        second_job.id,
        client=FakeEmbeddingClient(),
        session_factory=session_factory,
    )
    db_session.expire_all()

    refreshed = rag_repository.get_job(db_session, second_job.id)
    assert refreshed is not None
    assert refreshed.status == "completed", refreshed.error

    chunks = rag_repository.list_chunks(db_session, file_row.id)
    texts = [chunk.text for chunk in chunks]
    assert "人工修正后的切片内容" in texts
    manual = [chunk for chunk in chunks if chunk.is_manual]
    assert manual and manual[0].chunk_index >= rag_repository.MANUAL_INDEX_BASE
    assert any(chunk.chunk_kind == "auto" for chunk in chunks)


def test_embedding_failure_cleans_auto_chunks_but_keeps_manual(
    db_session: Session,
    session_factory: sessionmaker[Session],
) -> None:
    file_row = _file_with_pages(db_session)
    _manual_chunk(db_session, file_row)
    job = rag_repository.create_job(
        db_session, file_id=file_row.id, embedding_model="fake-embed"
    )
    db_session.commit()

    run_job(
        job.id,
        client=FailingEmbeddingClient(),
        session_factory=session_factory,
    )

    db_session.expire_all()
    failed = rag_repository.get_job(db_session, job.id)
    assert failed is not None
    assert failed.status == "failed"
    assert failed.error_code == "embedding_failed"
    assert failed.retryable is True
    assert "Embedding" in (failed.retry_hint or "")

    chunks = rag_repository.list_chunks(db_session, file_row.id)
    assert [chunk.chunk_kind for chunk in chunks] == ["qa"]
    assert chunks[0].is_manual is True


def test_cancelled_job_cleans_auto_chunks_but_keeps_manual(
    db_session: Session,
    session_factory: sessionmaker[Session],
) -> None:
    file_row = _file_with_pages(db_session)
    _manual_chunk(db_session, file_row)
    job = rag_repository.create_job(
        db_session, file_id=file_row.id, embedding_model="fake-embed"
    )
    job.cancel_requested = True
    db_session.commit()

    run_job(
        job.id,
        client=FakeEmbeddingClient(),
        session_factory=session_factory,
    )

    db_session.expire_all()
    cancelled = rag_repository.get_job(db_session, job.id)
    assert cancelled is not None
    assert cancelled.status == "cancelled"
    assert cancelled.error_code == "cancelled"
    chunks = rag_repository.list_chunks(db_session, file_row.id)
    assert [chunk.chunk_kind for chunk in chunks] == ["qa"]
