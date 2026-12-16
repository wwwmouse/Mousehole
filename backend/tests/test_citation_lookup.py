from __future__ import annotations

import io
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.rag import repository as rag_repository


def test_get_single_chunk_by_id(client: TestClient, db_session: Session) -> None:
    uploaded = client.post(
        "/api/v1/files",
        files={"file": ("sample.md", io.BytesIO(b"# Heading\n\nChunk text."), "text/markdown")},
    )
    assert uploaded.status_code == 201
    file_id = uuid.UUID(uploaded.json()["id"])

    chunk = rag_repository.add_chunk(
        db_session,
        file_id=file_id,
        chunk_index=0,
        page_start=2,
        page_end=2,
        heading_path="第一章 > 核心指标",
        block_type="paragraph",
        chunk_kind="auto",
        is_manual=False,
        text="核心指标在 2026 年达到 93.3% 召回率。",
        char_count=22,
        content_hash="abc123",
    )
    db_session.commit()

    resp = client.get(f"/api/v1/files/{file_id}/chunks/{chunk.id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == str(chunk.id)
    assert body["page_start"] == 2
    assert body["heading_path"] == "第一章 > 核心指标"
    assert "93.3%" in body["text"]

    # 不存在的 chunk_id 或跨文件查询应返回 404
    missing = client.get(f"/api/v1/files/{file_id}/chunks/{uuid.uuid4()}")
    assert missing.status_code == 404

    other = client.post(
        "/api/v1/files",
        files={"file": ("other.md", io.BytesIO(b"# Other"), "text/markdown")},
    )
    other_id = other.json()["id"]
    mismatch = client.get(f"/api/v1/files/{other_id}/chunks/{chunk.id}")
    assert mismatch.status_code == 404


def test_get_single_chunk_returns_accurate_zero_based_position(
    client: TestClient, db_session: Session
) -> None:
    uploaded = client.post(
        "/api/v1/files",
        files={"file": ("big.md", io.BytesIO(b"# Big"), "text/markdown")},
    )
    assert uploaded.status_code == 201
    file_id = uuid.UUID(uploaded.json()["id"])

    chunks = []
    for idx in range(60):
        chunks.append(
            rag_repository.add_chunk(
                db_session,
                file_id=file_id,
                chunk_index=idx,
                page_start=(idx // 3) + 1,
                page_end=(idx // 3) + 1,
                text=f"切片正文 #{idx}",
                char_count=8,
                content_hash=f"h-{idx}",
            )
        )
    manual = rag_repository.add_chunk(
        db_session,
        file_id=file_id,
        chunk_index=1_000_000,
        page_start=1,
        page_end=1,
        chunk_kind="qa",
        is_manual=True,
        text="Q: 问题\nA: 回答",
        char_count=12,
        content_hash="h-qa",
    )
    db_session.commit()

    page2_target = chunks[55]
    resp_page2 = client.get(f"/api/v1/files/{file_id}/chunks/{page2_target.id}")
    assert resp_page2.status_code == 200
    assert resp_page2.json()["position"] == 55

    resp_manual = client.get(f"/api/v1/files/{file_id}/chunks/{manual.id}")
    assert resp_manual.status_code == 200
    assert resp_manual.json()["position"] == 60

