"""文档画像：物理属性、LLM 标签、人工修正与失败兜底。"""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.modules.file import profile_service
from app.modules.file.models import File
from app.modules.ocr import repository as ocr_repository
from app.modules.rag import repository as rag_repository
from app.modules.rag import tagging
from app.modules.rag.service import run_job
from app.modules.rag.tagging import ProfileTags, TagExtraction, build_outline
from app.shared.exceptions import ProviderError


class FakeEmbeddingClient:
    def __init__(self, model: str = "fake-embed") -> None:
        self.config = SimpleNamespace(model=model)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(text) % 7), 1.0] for text in texts]


def _file_with_pages(session: Session, pages: list[tuple[int, str]]) -> File:
    file_row = File(
        filename="profile.pdf",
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


def _run_index(
    session: Session,
    session_factory: sessionmaker[Session],
    file_row: File,
) -> uuid.UUID:
    job = rag_repository.create_job(
        session, file_id=file_row.id, embedding_model="fake-embed"
    )
    session.commit()
    run_job(
        job.id,
        client=FakeEmbeddingClient(),
        session_factory=session_factory,
    )
    return job.id


def _tags(**overrides) -> TagExtraction:
    values = {
        "doc_type": "teaching_material",
        "keywords": ["培养方案", "课程"],
        "summary": "某专业培养方案",
        "language": "zh",
    }
    values.update(overrides)
    return TagExtraction(tags=ProfileTags(**values), model="fake/model")


def test_index_fills_physical_and_llm_tags(
    client: TestClient,
    db_session: Session,
    session_factory: sessionmaker[Session],
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        tagging, "extract_tags", lambda *args, **kwargs: _tags()
    )
    file_row = _file_with_pages(
        db_session, [(1, "# 培养方案\n\n课程设置与学分要求。")]
    )
    _run_index(db_session, session_factory, file_row)
    db_session.expire_all()

    profile = client.get(f"/api/v1/files/{file_row.id}/profile").json()
    assert profile["doc_type"] == "teaching_material"
    assert profile["keywords"] == ["培养方案", "课程"]
    assert profile["summary"] == "某专业培养方案"
    assert profile["meta_status"] == "completed"
    assert profile["meta_model"] == "fake/model"
    assert profile["page_count"] == 1
    assert profile["section_count"] == 1
    assert profile["word_count"] > 0

    detail = client.get(f"/api/v1/files/{file_row.id}").json()
    assert detail["profile"]["doc_type"] == "teaching_material"

    listing = client.get("/api/v1/files").json()
    assert listing[0]["doc_type"] == "teaching_material"
    assert listing[0]["keywords"] == ["培养方案", "课程"]


def test_manual_edit_survives_reindex(
    client: TestClient,
    db_session: Session,
    session_factory: sessionmaker[Session],
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        tagging, "extract_tags", lambda *args, **kwargs: _tags()
    )
    file_row = _file_with_pages(db_session, [(1, "第一页正文。")])
    _run_index(db_session, session_factory, file_row)
    db_session.expire_all()

    updated = client.patch(
        f"/api/v1/files/{file_row.id}/profile",
        json={
            "doc_type": "policy",
            "keywords": ["人工关键词"],
            "summary": "人工摘要",
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["user_edited"] is True
    assert updated.json()["doc_type"] == "policy"

    # 再索引一次，自动标签换成别的值：人工结果必须保留。
    monkeypatch.setattr(
        tagging,
        "extract_tags",
        lambda *args, **kwargs: _tags(
            doc_type="report", keywords=["自动关键词"], summary="自动摘要"
        ),
    )
    _run_index(db_session, session_factory, file_row)
    db_session.expire_all()

    profile = client.get(f"/api/v1/files/{file_row.id}/profile").json()
    assert profile["doc_type"] == "policy"
    assert profile["keywords"] == ["人工关键词"]
    assert profile["summary"] == "人工摘要"
    assert profile["meta_status"] == "completed"


def test_index_without_provider_marks_skipped(
    client: TestClient,
    db_session: Session,
    session_factory: sessionmaker[Session],
) -> None:
    # conftest 的 autouse fixture 让 extract_tags 抛 ProviderNotConfiguredError。
    file_row = _file_with_pages(db_session, [(1, "正文内容。")])
    job_id = _run_index(db_session, session_factory, file_row)
    db_session.expire_all()

    job = rag_repository.get_job(db_session, job_id)
    assert job is not None and job.status == "completed"
    profile = client.get(f"/api/v1/files/{file_row.id}/profile").json()
    assert profile["meta_status"] == "skipped"
    assert "未配置模型" in profile["meta_error"]
    assert profile["word_count"] > 0


def test_tagging_failure_does_not_fail_index(
    client: TestClient,
    db_session: Session,
    session_factory: sessionmaker[Session],
    monkeypatch,
) -> None:
    def _boom(*args, **kwargs):
        raise ProviderError("模型超时")

    monkeypatch.setattr(tagging, "extract_tags", _boom)
    file_row = _file_with_pages(db_session, [(1, "正文内容。")])
    job_id = _run_index(db_session, session_factory, file_row)
    db_session.expire_all()

    job = rag_repository.get_job(db_session, job_id)
    assert job is not None and job.status == "completed"
    profile = client.get(f"/api/v1/files/{file_row.id}/profile").json()
    assert profile["meta_status"] == "failed"
    assert "模型超时" in profile["meta_error"]


def test_refresh_without_provider_returns_explicit_error(
    client: TestClient,
) -> None:
    uploaded = client.post(
        "/api/v1/files",
        files={"file": ("notes.txt", b"hello profile", "text/plain")},
    )
    file_id = uploaded.json()["id"]

    # autouse fixture 让 tagging 抛 ProviderNotConfiguredError（422）。
    refreshed = client.post(f"/api/v1/files/{file_id}/profile/refresh")
    assert refreshed.status_code == 422
    assert refreshed.json()["error"]["code"] == "provider_not_configured"

    # 物理属性已经落库，说明「失败但留痕」而不是什么都没发生。
    profile = client.get(f"/api/v1/files/{file_id}/profile").json()
    assert profile is not None
    assert profile["word_count"] > 0


def test_profile_patch_rejects_invalid_doc_type(client: TestClient) -> None:
    uploaded = client.post(
        "/api/v1/files",
        files={"file": ("notes.txt", b"hello profile", "text/plain")},
    )
    file_id = uploaded.json()["id"]

    invalid = client.patch(
        f"/api/v1/files/{file_id}/profile", json={"doc_type": "unknown"}
    )
    assert invalid.status_code == 422


def test_profile_tags_normalize_dirty_values() -> None:
    tags = ProfileTags(
        doc_type="not-a-type",
        keywords=[" 课程 ", "课程", "", "x" * 40],
        summary="  " + "摘" * 200,
        language="fr",
    )

    assert tags.doc_type == "other"
    assert tags.keywords == ["课程", "x" * 20]
    assert len(tags.summary) == 120
    assert tags.language == "other"


def test_build_outline_respects_budget() -> None:
    pages = [(1, "# 标题\n\n" + "正文。" * 2000)]
    outline = build_outline(pages, max_chars=200)

    assert len(outline) <= 200
    assert "# 标题" in outline


def test_compute_physical_counts_structure() -> None:
    text = (
        "# 一\n\n| a | b |\n| --- | --- |\n| 1 | 2 |\n\n"
        "## Sheet: 成绩\n\n## 二\n\n正文"
    )
    metrics = profile_service.compute_physical(text, page_count=3)

    assert metrics.page_count == 3
    assert metrics.section_count == 3
    assert metrics.table_count == 1
    assert metrics.sheet_count == 1
    assert metrics.word_count == len(text)
