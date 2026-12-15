"""RAG index/retrieval tests using a fake embedding client."""

from __future__ import annotations

import hashlib
import uuid
from types import SimpleNamespace

from sqlalchemy.orm import Session, sessionmaker

from app.modules.file.models import File
from app.modules.ocr import repository as ocr_repository
from app.modules.ocr import service as ocr_service
from app.modules.rag import queue, repository as rag_repository
from app.modules.rag.context import build_chat_context
from app.modules.rag.retriever import retrieve
from app.modules.rag.service import _apply_page_stats, invalidate_file, run_job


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


def test_invalidate_file_keeps_chunks_while_index_job_active(
    db_session: Session,
    session_factory: sessionmaker[Session],
) -> None:
    file_row = _add_file_with_pages(db_session, [(1, "页文本。" * 100)])
    job = rag_repository.create_job(
        db_session, file_id=file_row.id, embedding_model="fake-embed"
    )
    db_session.commit()
    run_job(job.id, client=FakeEmbeddingClient(), session_factory=session_factory)
    assert rag_repository.chunk_count(db_session, [file_row.id]) > 0

    active = rag_repository.create_job(
        db_session, file_id=file_row.id, embedding_model="fake-embed"
    )
    db_session.commit()

    invalidate_file(db_session, file_row.id)

    # 运行中的索引任务仍在使用分片，不能在这里被删掉（否则 embed 会撞外键）。
    assert rag_repository.chunk_count(db_session, [file_row.id]) > 0
    db_session.expire_all()
    still = rag_repository.get_job(db_session, active.id)
    assert still is not None and still.status == "pending"


def test_prepare_file_reuses_active_ocr_job(
    db_session: Session,
    session_factory: sessionmaker[Session],
    monkeypatch,
) -> None:
    file_row = File(
        filename="scan.pdf",
        storage_key=f"objects/test/{uuid.uuid4().hex}.pdf",
        file_type="pdf",
        mime_type="application/pdf",
        size=100,
        content_hash=uuid.uuid4().hex * 2,
    )
    db_session.add(file_row)
    db_session.commit()
    db_session.refresh(file_row)
    active = ocr_repository.create_job(
        db_session,
        file_id=file_row.id,
        route="text",
        total_pages=1,
        image_coverage=0.0,
    )
    db_session.commit()

    def fake_wait(job_id, *, session_factory, progress, should_cancel=None):
        with session_factory() as probe:
            ocr_repository.add_page(
                probe,
                file_id=file_row.id,
                page_no=1,
                text="准备完成。",
                text_source="native",
            )
            job = ocr_repository.get_job(probe, job_id)
            ocr_repository.mark_started(probe, job)
            ocr_repository.mark_completed(probe, job)
            probe.commit()
        return "completed"

    monkeypatch.setattr(ocr_service, "_wait_for_ocr_job", fake_wait)

    assert (
        ocr_service.prepare_file(
            db_session, file_row, session_factory=session_factory
        )
        is None
    )
    db_session.expire_all()
    latest = ocr_repository.latest_job(db_session, file_row.id)
    assert latest is not None and latest.id == active.id


def test_index_waits_for_active_ocr_before_using_partial_pages(
    db_session: Session,
    session_factory: sessionmaker[Session],
    monkeypatch,
) -> None:
    file_row = _add_file_with_pages(db_session, [(1, "第一页。" * 80)])
    ocr_job = ocr_repository.create_job(
        db_session,
        file_id=file_row.id,
        route="text",
        total_pages=2,
        image_coverage=0.0,
    )
    db_session.commit()

    def fake_wait(job_id, *, session_factory, progress, should_cancel=None):
        with session_factory() as probe:
            ocr_repository.add_page(
                probe,
                file_id=file_row.id,
                page_no=2,
                text="第二页。" * 80,
                text_source="native",
            )
            job = ocr_repository.get_job(probe, job_id)
            ocr_repository.mark_started(probe, job)
            ocr_repository.mark_completed(probe, job)
            probe.commit()
        return "completed"

    monkeypatch.setattr(ocr_service, "_wait_for_ocr_job", fake_wait)
    job = rag_repository.create_job(
        db_session, file_id=file_row.id, embedding_model="fake-embed"
    )
    db_session.commit()
    run_job(job.id, client=FakeEmbeddingClient(), session_factory=session_factory)

    db_session.expire_all()
    latest = rag_repository.get_job(db_session, job.id)
    assert latest is not None and latest.status == "completed"
    assert latest.total_pages == 2
    assert ocr_repository.latest_job(db_session, file_row.id).id == ocr_job.id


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


def test_stale_worker_does_not_delete_chunks_or_fail_reclaimed_job(
    db_session: Session,
    session_factory: sessionmaker[Session],
) -> None:
    """已失租的老 Worker 报错时，不能删掉新 Worker 正在使用的分片或覆盖其任务状态。"""
    file_row = _add_file_with_pages(db_session, [(1, "租约保护内容。" * 100)])
    job = rag_repository.create_job(
        db_session, file_id=file_row.id, embedding_model="fake-embed"
    )
    db_session.commit()
    claimed = queue.claim(db_session, "worker-1")
    assert claimed is not None

    class HijackingEmbeddingClient:
        def embed_texts(self, texts: list[str]) -> list[list[float]]:
            # 模拟 worker-1 在长耗时阶段失联，任务已被 reaper 重排并被 worker-2 接管。
            with session_factory() as other:
                reclaimed = rag_repository.get_job(other, job.id)
                assert reclaimed is not None
                reclaimed.locked_by = "worker-2"
                other.commit()
            raise RuntimeError("stale worker failure")

    run_job(
        job.id,
        client=HijackingEmbeddingClient(),
        session_factory=session_factory,
        worker_id="worker-1",
    )

    db_session.expire_all()
    current = rag_repository.get_job(db_session, job.id)
    assert current is not None
    assert current.status == "running"
    assert current.locked_by == "worker-2"
    assert rag_repository.chunk_count(db_session, [file_row.id]) > 0


def test_prepare_file_propagates_waited_ocr_failure_without_restarting(
    db_session: Session,
    session_factory: sessionmaker[Session],
    monkeypatch,
) -> None:
    """等待中的已有 OCR 任务失败时，应直接向上暴露原错误并允许重试，而非静默再起新任务。"""
    file_row = File(
        filename="broken.pdf",
        storage_key=f"objects/test/{uuid.uuid4().hex}.pdf",
        file_type="pdf",
        mime_type="application/pdf",
        size=100,
        content_hash=uuid.uuid4().hex * 2,
    )
    db_session.add(file_row)
    db_session.commit()
    db_session.refresh(file_row)
    ocr_job = ocr_repository.create_job(
        db_session,
        file_id=file_row.id,
        route="ocr",
        total_pages=3,
        image_coverage=100.0,
    )
    db_session.commit()

    def fake_wait(job_id, *, session_factory, progress, should_cancel=None):
        with session_factory() as probe:
            active = ocr_repository.get_job(probe, job_id)
            assert active is not None
            ocr_repository.mark_failed(probe, active, "VLM 服务超时")
            probe.commit()
        return "failed"

    monkeypatch.setattr(ocr_service, "_wait_for_ocr_job", fake_wait)

    job = rag_repository.create_job(
        db_session, file_id=file_row.id, embedding_model="fake-embed"
    )
    db_session.commit()
    run_job(job.id, client=FakeEmbeddingClient(), session_factory=session_factory)

    db_session.expire_all()
    latest = rag_repository.get_job(db_session, job.id)
    assert latest is not None
    assert latest.status == "failed"
    assert latest.error_code == "ocr_failed"
    assert latest.retryable is True
    assert "VLM 服务超时" in (latest.error or "")
    # 确认没有额外新建第二个 OcrJob
    assert ocr_repository.latest_job(db_session, file_row.id).id == ocr_job.id


def test_prepare_file_wait_honors_cancel(
    db_session: Session,
    session_factory: sessionmaker[Session],
    monkeypatch,
) -> None:
    """等待已有 OCR 任务期间收到取消请求时，应立即中止并标记 IndexJob 为 cancelled。"""
    file_row = File(
        filename="wait-cancel.pdf",
        storage_key=f"objects/test/{uuid.uuid4().hex}.pdf",
        file_type="pdf",
        mime_type="application/pdf",
        size=100,
        content_hash=uuid.uuid4().hex * 2,
    )
    db_session.add(file_row)
    db_session.commit()
    db_session.refresh(file_row)
    ocr_repository.create_job(
        db_session,
        file_id=file_row.id,
        route="ocr",
        total_pages=10,
        image_coverage=100.0,
    )
    db_session.commit()

    job = rag_repository.create_job(
        db_session, file_id=file_row.id, embedding_model="fake-embed"
    )
    job.cancel_requested = True
    db_session.commit()

    monkeypatch.setattr(ocr_service, "_OCR_WAIT_POLL_SECONDS", 0.01)
    run_job(job.id, client=FakeEmbeddingClient(), session_factory=session_factory)

    db_session.expire_all()
    latest = rag_repository.get_job(db_session, job.id)
    assert latest is not None
    assert latest.status == "cancelled"


def test_apply_page_stats_preserves_failed_pages(db_session: Session) -> None:
    """存在部分 OCR 失败页时，索引任务统计应保留真实总页数与 failed_pages。"""
    file_row = _add_file_with_pages(
        db_session,
        [(1, "文本1"), (2, "文本2"), (3, "文本3")],
    )
    ocr_repository.add_page(
        db_session,
        file_id=file_row.id,
        page_no=4,
        text="OCR 第4页",
        text_source="ocr",
    )
    ocr_job = ocr_repository.create_job(
        db_session,
        file_id=file_row.id,
        route="mixed",
        total_pages=5,
        image_coverage=40.0,
    )
    ocr_repository.mark_started(db_session, ocr_job)
    ocr_repository.mark_progress(db_session, ocr_job, 5)
    ocr_repository.mark_completed(db_session, ocr_job, warning="1 页 OCR 失败")
    index_job = rag_repository.create_job(
        db_session, file_id=file_row.id, embedding_model="fake-embed"
    )
    db_session.commit()

    pages = ocr_service.list_all_pages(db_session, file_row.id)
    _apply_page_stats(db_session, index_job, pages)
    db_session.refresh(index_job)

    assert index_job.total_pages == 5
    assert index_job.processed_pages == 5
    assert index_job.native_pages == 3
    assert index_job.ocr_pages == 1
    assert index_job.failed_pages == 1
