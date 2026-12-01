"""RAG index/retrieval tests using a fake embedding client."""

from __future__ import annotations

import hashlib
import uuid
from types import SimpleNamespace

from sqlalchemy.orm import Session, sessionmaker

from app.modules.file.models import File
from app.modules.ocr import repository as ocr_repository
from app.modules.rag import repository as rag_repository
from app.modules.rag.context import build_chat_context
from app.modules.rag.retriever import retrieve
from app.modules.rag.service import invalidate_file, run_job


class FakeEmbeddingClient:
    def __init__(self, model: str = "fake-embed") -> None:
        self.config = SimpleNamespace(model=model)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        result: list[list[float]] = []
        for text in texts:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            result.append(
                [
                    float(digest[0]) / 255.0,
                    float(digest[1]) / 255.0,
                    1.0,
                ]
            )
        return result


def _add_file_with_pages(
    session: Session, pages: list[tuple[int, str]]
) -> File:
    file_row = File(
        filename="rag-test.pdf",
        storage_key=f"objects/test/{uuid.uuid4().hex}.pdf",
        file_type="pdf",
        mime_type="application/pdf",
        size=100,
        content_hash=uuid.uuid4().hex * 2,
    )
    session.add(file_row)
    session.flush()
    for page_no, text in pages:
        ocr_repository.add_page(
            session,
            file_id=file_row.id,
            page_no=page_no,
            text=text,
            text_source="native",
        )
    session.commit()
    session.refresh(file_row)
    return file_row


def test_index_job_creates_chunks_and_embeddings(
    db_session: Session,
    session_factory: sessionmaker[Session],
) -> None:
    file_row = _add_file_with_pages(
        db_session,
        [
            (1, "第一页课程介绍。" * 80),
            (2, "第二页培养目标。" * 80),
        ],
    )
    job = rag_repository.create_job(
        db_session,
        file_id=file_row.id,
        embedding_model="fake-embed",
    )
    db_session.commit()

    run_job(
        job.id,
        client=FakeEmbeddingClient(),
        session_factory=session_factory,
    )

    refreshed = rag_repository.get_job(db_session, job.id)
    assert refreshed is not None
    db_session.expire_all()
    refreshed = rag_repository.get_job(db_session, job.id)
    assert refreshed is not None
    assert refreshed.status == "completed"
    assert refreshed.processed_chunks == refreshed.total_chunks
    assert refreshed.total_chunks > 0
    chunks = rag_repository.list_chunks(db_session, file_row.id)
    assert chunks
    rows = rag_repository.list_chunks_with_embeddings(
        db_session, [file_row.id], model="fake-embed"
    )
    assert len(rows) == len(chunks)


def test_retrieve_filters_by_file_and_returns_context(
    db_session: Session,
    session_factory: sessionmaker[Session],
) -> None:
    file_row = _add_file_with_pages(
        db_session,
        [
            (1, "培养目标：本专业培养计算机人才。" * 40),
            (2, "课程安排：高等数学、大学英语。" * 40),
        ],
    )
    job = rag_repository.create_job(
        db_session,
        file_id=file_row.id,
        embedding_model="fake-embed",
    )
    db_session.commit()
    client = FakeEmbeddingClient()
    run_job(job.id, client=client, session_factory=session_factory)

    candidates = retrieve(
        db_session,
        [file_row.id],
        "培养目标是什么",
        client=client,
        model="fake-embed",
        top_k=5,
    )
    assert candidates
    assert all(item.chunk.file_id == file_row.id for item in candidates)

    context = build_chat_context(
        db_session,
        [file_row.id],
        "培养目标是什么",
        budget_tokens=2000,
        client=client,
    )
    assert context is not None
    assert "[S1]" in context.text
    assert context.citations
    assert context.citations[0]["source_id"] == "S1"
    assert context.citations[0]["file_id"] == str(file_row.id)


def test_invalidate_file_removes_chunks_and_old_job(
    db_session: Session,
    session_factory: sessionmaker[Session],
) -> None:
    file_row = _add_file_with_pages(
        db_session,
        [(1, "页文本。" * 100)],
    )
    job = rag_repository.create_job(
        db_session,
        file_id=file_row.id,
        embedding_model="fake-embed",
    )
    db_session.commit()
    run_job(
        job.id,
        client=FakeEmbeddingClient(),
        session_factory=session_factory,
    )
    assert rag_repository.chunk_count(db_session, [file_row.id]) > 0

    invalidate_file(db_session, file_row.id)
    assert rag_repository.chunk_count(db_session, [file_row.id]) == 0
    db_session.expire_all()
    old_job = rag_repository.get_job(db_session, job.id)
    assert old_job is not None
    assert old_job.status == "failed"
    assert "重新建立索引" in (old_job.error or "")


def test_retrieval_context_exposes_heading_path(
    db_session: Session,
    session_factory: sessionmaker[Session],
) -> None:
    """章节路径必须进入切片、上下文标题与 citation。"""
    file_row = _add_file_with_pages(
        db_session,
        [(1, "# 培养方案\n\n培养目标：本专业培养计算机人才。")],
    )
    job = rag_repository.create_job(
        db_session,
        file_id=file_row.id,
        embedding_model="fake-embed",
    )
    db_session.commit()
    client = FakeEmbeddingClient()
    run_job(job.id, client=client, session_factory=session_factory)

    chunks = rag_repository.list_chunks(db_session, file_row.id)
    assert chunks
    assert chunks[0].heading_path == "培养方案"
    assert chunks[0].block_type == "paragraph"
    assert chunks[0].chunk_kind == "auto"

    context = build_chat_context(
        db_session,
        [file_row.id],
        "培养目标是什么",
        budget_tokens=2000,
        client=client,
    )
    assert context is not None
    assert "· 培养方案" in context.text
    assert context.citations[0]["heading_path"] == "培养方案"
    assert context.citations[0]["chunk_kind"] == "auto"
