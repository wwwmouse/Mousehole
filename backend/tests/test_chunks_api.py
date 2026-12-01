"""切片治理：列表、编辑重嵌入、QA 补丁、删除与召回加权。"""

from __future__ import annotations

import hashlib
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.rag import chunk_service, repository
from app.modules.rag.context import _source_header
from app.modules.rag.models import ChunkEmbedding, FileChunk
from app.modules.rag.reranker import rerank
from app.modules.rag.retriever import RetrievedChunk
from app.shared.exceptions import ProviderError


class FakeEmbeddingClient:
    def __init__(self, *args, **kwargs) -> None:
        self.config = SimpleNamespace(model="fake-embed")

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[0.1, 0.2, 1.0] for _ in texts]

    def close(self) -> None:
        pass


class FailingEmbeddingClient:
    def __init__(self, *args, **kwargs) -> None:
        self.config = SimpleNamespace(model="fake-embed")

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        raise ProviderError("embedding down")

    def close(self) -> None:
        pass


def _upload(client: TestClient) -> str:
    uploaded = client.post(
        "/api/v1/files",
        files={"file": ("notes.md", b"# title\n\nbody", "text/markdown")},
    )
    assert uploaded.status_code == 201, uploaded.text
    return uploaded.json()["id"]


def _add_chunk(
    session: Session,
    file_id: uuid.UUID,
    *,
    index: int,
    text: str,
    kind: str = "auto",
    manual: bool = False,
) -> FileChunk:
    chunk = repository.add_chunk(
        session,
        file_id=file_id,
        chunk_index=index,
        page_start=1,
        page_end=1,
        text=text,
        char_count=len(text),
        content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        heading_path="第一章",
        block_type="paragraph",
        chunk_kind=kind,
        is_manual=manual,
    )
    session.commit()
    return chunk


def test_list_chunks_with_pagination_and_kind_filter(
    client: TestClient, db_session: Session
) -> None:
    file_id = uuid.UUID(_upload(client))
    _add_chunk(db_session, file_id, index=0, text="自动一")
    _add_chunk(db_session, file_id, index=1, text="自动二")
    _add_chunk(
        db_session,
        file_id,
        index=repository.MANUAL_INDEX_BASE,
        text="Q: 学制？\nA: 四年。",
        kind="qa",
        manual=True,
    )

    listing = client.get(f"/api/v1/files/{file_id}/chunks").json()
    assert listing["total"] == 3
    assert [item["chunk_index"] for item in listing["items"]] == [
        0,
        1,
        repository.MANUAL_INDEX_BASE,
    ]

    only_qa = client.get(
        f"/api/v1/files/{file_id}/chunks", params={"kind": "qa"}
    ).json()
    assert only_qa["total"] == 1
    assert only_qa["items"][0]["chunk_kind"] == "qa"
    assert only_qa["items"][0]["is_manual"] is True


def test_edit_chunk_reembeds_and_marks_manual(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    monkeypatch.setattr(chunk_service, "EmbeddingClient", FakeEmbeddingClient)
    file_id = uuid.UUID(_upload(client))
    chunk = _add_chunk(db_session, file_id, index=0, text="原始内容")

    updated = client.patch(
        f"/api/v1/files/{file_id}/chunks/{chunk.id}",
        json={"text": "  人工修正后的内容  "},
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["text"] == "人工修正后的内容"
    assert body["is_manual"] is True
    assert body["char_count"] == len("人工修正后的内容")

    db_session.expire_all()
    model = get_settings().rag_embedding_model
    embedding = db_session.scalars(
        select(ChunkEmbedding).where(
            ChunkEmbedding.chunk_id == chunk.id,
            ChunkEmbedding.model == model,
        )
    ).first()
    assert embedding is not None
    assert embedding.dimensions == 3


def test_edit_chunk_rolls_back_when_embedding_fails(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    monkeypatch.setattr(
        chunk_service, "EmbeddingClient", FailingEmbeddingClient
    )
    file_id = uuid.UUID(_upload(client))
    chunk = _add_chunk(db_session, file_id, index=0, text="原始内容")

    failed = client.patch(
        f"/api/v1/files/{file_id}/chunks/{chunk.id}",
        json={"text": "不应该写入"},
    )
    assert failed.status_code == 502

    db_session.expire_all()
    stored = db_session.get(FileChunk, chunk.id)
    assert stored is not None
    assert stored.text == "原始内容"
    assert stored.is_manual is False


def test_create_qa_patch_and_assign_manual_index(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    monkeypatch.setattr(chunk_service, "EmbeddingClient", FakeEmbeddingClient)
    file_id = uuid.UUID(_upload(client))

    first = client.post(
        f"/api/v1/files/{file_id}/chunks",
        json={"question": "学制几年？", "answer": "四年。"},
    )
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["chunk_kind"] == "qa"
    assert body["is_manual"] is True
    assert body["chunk_index"] >= repository.MANUAL_INDEX_BASE
    assert body["text"] == "Q: 学制几年？\nA: 四年。"

    second = client.post(
        f"/api/v1/files/{file_id}/chunks",
        json={"question": "第二个问题？", "answer": "第二个答案。"},
    ).json()
    assert second["chunk_index"] == body["chunk_index"] + 1

    db_session.expire_all()
    model = get_settings().rag_embedding_model
    assert db_session.scalars(
        select(ChunkEmbedding).where(
            ChunkEmbedding.chunk_id == uuid.UUID(body["id"]),
            ChunkEmbedding.model == model,
        )
    ).first() is not None


def test_delete_chunk(client: TestClient, db_session: Session) -> None:
    file_id = uuid.UUID(_upload(client))
    chunk = _add_chunk(db_session, file_id, index=0, text="待删除")

    deleted = client.delete(f"/api/v1/files/{file_id}/chunks/{chunk.id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/files/{file_id}/chunks").json()["total"] == 0


def test_blank_chunk_text_is_rejected(
    client: TestClient, db_session: Session
) -> None:
    file_id = uuid.UUID(_upload(client))
    chunk = _add_chunk(db_session, file_id, index=0, text="原始")

    rejected = client.patch(
        f"/api/v1/files/{file_id}/chunks/{chunk.id}",
        json={"text": "   "},
    )
    assert rejected.status_code == 422


def test_qa_patch_wins_ties_in_rerank() -> None:
    def _candidate(kind: str) -> RetrievedChunk:
        chunk = SimpleNamespace(
            file_id=uuid.uuid4(),
            content_hash=f"hash-{kind}",
            chunk_kind=kind,
        )
        return RetrievedChunk(chunk=chunk, vector_score=0.8, keyword_score=0.0)

    ranked = rerank([_candidate("auto"), _candidate("qa")], top_k=2)

    assert ranked[0].chunk.chunk_kind == "qa"


def test_source_header_marks_manual_patch() -> None:
    chunk = SimpleNamespace(
        page_start=1, page_end=1, heading_path=None, chunk_kind="qa"
    )
    header = _source_header("S1", "手册.pdf", chunk)
    assert "[人工补丁]" in header
