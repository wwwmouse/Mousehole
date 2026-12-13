"""Tests for hybrid (vector + lexical RRF) retrieval in rag.retriever."""

from __future__ import annotations

import hashlib
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy.orm import Session

from app.modules.file.models import File
from app.modules.rag import repository as rag_repository
from app.modules.rag.retriever import RRF_K, keyword_score, retrieve, retrieve_many


class _ControlledEmbeddingClient:
    """Returns controllable vectors by text prefix so lexical rescue is testable."""

    def __init__(self, mapping: dict[str, list[float]]) -> None:
        self.config = SimpleNamespace(model="ctrl-embed")
        self.mapping = mapping

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            matched = next(
                (vec for key, vec in self.mapping.items() if key in text),
                None,
            )
            vectors.append(matched or [0.0, 1.0])
        return vectors


def _create_file(session: Session) -> File:
    row = File(
        filename="curriculum.md",
        storage_key=f"objects/test/{uuid.uuid4().hex}.md",
        file_type="md",
        mime_type="text/markdown",
        size=100,
        content_hash=uuid.uuid4().hex * 2,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def _add_indexed_chunk(
    session: Session,
    *,
    file_id: uuid.UUID,
    index: int,
    text: str,
    vector: list[float],
    heading_path: str | None = None,
) -> None:
    chunk = rag_repository.add_chunk(
        session,
        file_id=file_id,
        chunk_index=index,
        page_start=1,
        page_end=1,
        text=text,
        char_count=len(text),
        content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        heading_path=heading_path,
    )
    rag_repository.add_embedding(
        session,
        chunk_id=chunk.id,
        model="ctrl-embed",
        vector=vector,
    )


def test_keyword_score_distinguishes_exact_codes() -> None:
    assert keyword_score("CS301", "CS301 数据结构课程要求") == 1.0
    assert keyword_score("CS301", "CS201 操作系统课程要求") == 0.0
    mixed = keyword_score("CS301 培养目标", "CS301 课程培养目标")
    other = keyword_score("CS301 培养目标", "CS201 课程培养目标")
    assert mixed > other


def test_lexical_rrf_rescues_low_vector_chunk(db_session: Session) -> None:
    file_row = _create_file(db_session)
    # Chunk 0 & 1 have higher vector similarity to query [1, 0], no lexical match.
    _add_indexed_chunk(
        db_session,
        file_id=file_row.id,
        index=0,
        text="普通概论课程说明，没有匹配关键词。",
        vector=[1.0, 0.0],
    )
    _add_indexed_chunk(
        db_session,
        file_id=file_row.id,
        index=1,
        text="另一段普通介绍内容，同样不包含目标编号。",
        vector=[0.9, 0.1],
    )
    # Chunk 2 has low vector similarity, but exact lexical match via heading + body.
    _add_indexed_chunk(
        db_session,
        file_id=file_row.id,
        index=2,
        text="本课程需要完成实验报告与代码验收。",
        heading_path="核心课程 > CS301",
        vector=[0.1, 0.99],
    )
    db_session.commit()

    client = _ControlledEmbeddingClient({"CS301": [1.0, 0.0]})
    results = retrieve(
        db_session,
        [file_row.id],
        "CS301 实验报告",
        client=client,
        model="ctrl-embed",
        top_k=2,
    )

    assert len(results) == 2
    assert any("CS301" in (item.chunk.heading_path or "") for item in results)
    rescued = next(
        item for item in results if "CS301" in (item.chunk.heading_path or "")
    )
    assert rescued.keyword_score == 1.0


def test_zero_lexical_match_preserves_vector_order(db_session: Session) -> None:
    file_row = _create_file(db_session)
    _add_indexed_chunk(
        db_session,
        file_id=file_row.id,
        index=0,
        text="第一段无关内容。",
        vector=[0.2, 0.98],
    )
    _add_indexed_chunk(
        db_session,
        file_id=file_row.id,
        index=1,
        text="第二段无关内容。",
        vector=[0.99, 0.1],
    )
    db_session.commit()

    client = _ControlledEmbeddingClient({"不存在的词": [1.0, 0.0]})
    results = retrieve(
        db_session,
        [file_row.id],
        "不存在的词",
        client=client,
        model="ctrl-embed",
        top_k=2,
    )

    assert [item.chunk.chunk_index for item in results] == [1, 0]
    assert all(item.keyword_score == 0.0 for item in results)


def test_rrf_k_must_be_positive() -> None:
    assert RRF_K == 60
    with pytest.raises(ValueError, match="rrf_k"):
        retrieve_many(None, [], [], rrf_k=0)
