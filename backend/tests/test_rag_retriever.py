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


def test_rerank_preserves_rrf_for_lexically_rescued_chunk(db_session: Session) -> None:
    from app.modules.rag.reranker import rerank

    file_row = _create_file(db_session)
    # 两个纯向量中高分干扰块（无精确词法命中）
    _add_indexed_chunk(
        db_session,
        file_id=file_row.id,
        index=0,
        text="一般性架构背景描述一，不含特定代号。",
        vector=[0.85, 0.52],
    )
    _add_indexed_chunk(
        db_session,
        file_id=file_row.id,
        index=1,
        text="一般性架构背景描述二，不含特定代号。",
        vector=[0.82, 0.57],
    )
    # 词法精确命中块：向量相似度偏低，但 RRF 融合后排在最前，rerank 后必须保持领先
    _add_indexed_chunk(
        db_session,
        file_id=file_row.id,
        index=2,
        text="编号 ERR-9042 的故障恢复手册与处理步骤。",
        vector=[0.2, 0.98],
    )
    db_session.commit()

    client = _ControlledEmbeddingClient({"ERR-9042": [1.0, 0.0]})
    candidates = retrieve(
        db_session,
        [file_row.id],
        "ERR-9042 处理步骤",
        client=client,
        model="ctrl-embed",
        top_k=3,
    )
    assert all(item.rrf_score > 0.0 for item in candidates)
    ranked = rerank(candidates, top_k=2)
    assert "ERR-9042" in ranked[0].chunk.text


def test_rerank_qa_boost_is_proportional_on_rrf() -> None:
    from app.modules.rag.reranker import rerank
    from app.modules.rag.retriever import RetrievedChunk

    def _make(idx: int, kind: str, rrf: float) -> RetrievedChunk:
        chunk = SimpleNamespace(
            file_id="f-1",
            content_hash=f"h-{idx}",
            chunk_kind=kind,
        )
        return RetrievedChunk(chunk=chunk, vector_score=0.5, keyword_score=0.0, rrf_score=rrf)

    # 相近 RRF 分时 QA 胜出
    close_ranked = rerank([_make(1, "auto", 0.016), _make(2, "qa", 0.016)], top_k=2)
    assert close_ranked[0].chunk.chunk_kind == "qa"

    # 但低分无关 QA 不应靠绝对加权反超强相关 Top-1
    far_ranked = rerank([_make(3, "auto", 0.032), _make(4, "qa", 0.010)], top_k=2)
    assert far_ranked[0].chunk.chunk_kind == "auto"


def test_multi_query_rrf_preserves_lexical_rescue(db_session: Session) -> None:
    file_row = _create_file(db_session)
    for idx in range(5):
        _add_indexed_chunk(
            db_session,
            file_id=file_row.id,
            index=idx,
            text=f"常规说明段落 {idx}，没有任何目标代码。",
            vector=[0.95 - idx * 0.02, 0.3],
        )
    _add_indexed_chunk(
        db_session,
        file_id=file_row.id,
        index=5,
        text="精确代号 X-7788 对应的限流阈值配置。",
        vector=[0.1, 0.99],
    )
    db_session.commit()

    client = _ControlledEmbeddingClient(
        {"主问题": [1.0, 0.0], "子问题A": [1.0, 0.0], "子问题B": [1.0, 0.0]}
    )
    results = retrieve_many(
        db_session,
        [file_row.id],
        ["主问题 X-7788", "子问题A", "子问题B"],
        client=client,
        model="ctrl-embed",
        top_k=2,
    )
    assert any("X-7788" in item.chunk.text for item in results)


def test_sumprod_cosine_matches_legacy_formula() -> None:
    import math
    import random

    from app.modules.rag.retriever import _cosine

    rng = random.Random(7)
    a = [rng.uniform(-1.0, 1.0) for _ in range(1024)]
    b = [rng.uniform(-1.0, 1.0) for _ in range(1024)]
    legacy = sum(x * y for x, y in zip(a, b, strict=True)) / (
        math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    )
    assert abs(_cosine(a, b) - legacy) < 1e-12
    assert _cosine([0.0, 0.0], [1.0, 2.0]) == 0.0
