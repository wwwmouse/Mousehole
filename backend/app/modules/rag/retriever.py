# 模块职责：RAG 混合召回：按可用文件过滤，并行融合向量余弦召回与词法关键词召回（RRF）。
# 对外函数：
# - retrieve(session, file_ids, query, *, client=None, model=..., top_k=...)：返回候选分片。
from __future__ import annotations

import math
import re
import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.modules.rag import repository
from app.modules.rag.embeddings import EmbeddingClient
from app.modules.rag.models import FileChunk

# RRF 平滑常数：60 来自 Cormack et al. (2009) 的经验值。
# 可由 Settings.rag_rrf_k / RAG_RRF_K 覆盖；调大更依赖多榜单共识，调小更偏向头部。
RRF_K = 60

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9._/-]*")
_CJK_SEGMENT_RE = re.compile(r"[\u4e00-\u9fff]+")


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    chunk: FileChunk
    vector_score: float
    keyword_score: float = 0.0

def _cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _bigrams(text: str) -> set[str]:
    compact = "".join(text.split())
    if len(compact) < 2:
        return {compact} if compact else set()
    return {compact[i : i + 2] for i in range(len(compact) - 1)}


def _cjk_bigrams(text: str) -> set[str]:
    grams: set[str] = set()
    for seg in _CJK_SEGMENT_RE.findall(text):
        if len(seg) < 2:
            grams.add(seg)
        else:
            for i in range(len(seg) - 1):
                grams.add(seg[i : i + 2])
    return grams


def _tokens(text: str) -> set[str]:
    return {tok.rstrip("._/-") for tok in _TOKEN_RE.findall(text.casefold()) if tok.rstrip("._/-")}


def keyword_score(query: str, text: str) -> float:
    """中英文混合词法分：精确字母数字词元匹配 + 中文字符 bigram 命中率。"""
    q_tokens = _tokens(query)
    q_cjk = _cjk_bigrams(query)
    if not q_tokens and not q_cjk:
        q = _bigrams(query)
        if not q:
            return 0.0
        return len(q & _bigrams(text)) / len(q)

    parts: list[float] = []
    if q_tokens:
        t_tokens = _tokens(text)
        parts.append(len(q_tokens & t_tokens) / len(q_tokens))
    if q_cjk:
        t_cjk = _cjk_bigrams(text)
        parts.append(len(q_cjk & t_cjk) / len(q_cjk))
    return sum(parts) / len(parts)


def retrieve(
    session: Session,
    file_ids: list[uuid.UUID],
    query: str,
    *,
    client: EmbeddingClient | None = None,
    model: str | None = None,
    top_k: int = 20,
    rrf_k: int = RRF_K,
) -> list[RetrievedChunk]:
    return retrieve_many(
        session,
        file_ids,
        [query],
        client=client,
        model=model,
        top_k=top_k,
        rrf_k=rrf_k,
    )


def retrieve_many(
    session: Session,
    file_ids: list[uuid.UUID],
    queries: list[str],
    *,
    client: EmbeddingClient | None = None,
    model: str | None = None,
    top_k: int = 20,
    rrf_k: int = RRF_K,
) -> list[RetrievedChunk]:
    """多 query 召回：取每个分片在所有 query 下的最高分。

    用于“比较多个专业/多个条件”的问题，避免单个 query 只偏向其中一个专业。
    """
    if rrf_k < 1:
        raise ValueError("rrf_k 必须 >= 1")
    cleaned = [query.strip() for query in queries if query.strip()]
    if not file_ids or not cleaned:
        return []
    owns_client = False
    if client is None:
        client = EmbeddingClient()
        owns_client = True
    model_name = model or client.config.model
    try:
        query_vectors = client.embed_texts(cleaned)
    finally:
        if owns_client:
            client.close()

    rows = repository.list_chunks_with_embeddings(
        session, file_ids, model=model_name
    )
    if not rows:
        return []

    # 每个 query 的向量召回排序 + 独立词法召回排序，使用 RRF 融合：
    # 1) 多专业/多条件 query 各自排序，避免语义偏向互相挤压；
    # 2) 独立词法通道直接参与一级召回，避免精确编号/专有名词在 top_k 前就被向量漏掉。
    score_matrix = [
        [
            _cosine(query_vector, embedding.vector)
            for query_vector in query_vectors
        ]
        for _chunk, embedding in rows
    ]
    lexical_scores = [
        max(
            (
                keyword_score(
                    query,
                    f"{chunk.heading_path} {chunk.text}"
                    if chunk.heading_path
                    else chunk.text,
                )
                for query in cleaned
            ),
            default=0.0,
        )
        for chunk, _embedding in rows
    ]
    rrf_scores = [0.0] * len(rows)
    for query_index in range(len(query_vectors)):
        ordered = sorted(
            range(len(rows)),
            key=lambda row_index: score_matrix[row_index][query_index],
            reverse=True,
        )
        for rank, row_index in enumerate(ordered, start=1):
            rrf_scores[row_index] += 1.0 / (rrf_k + rank)

    lexical_candidates = [
        row_index for row_index, score in enumerate(lexical_scores) if score > 0.0
    ]
    lexical_ordered = sorted(
        lexical_candidates,
        key=lambda row_index: lexical_scores[row_index],
        reverse=True,
    )
    for rank, row_index in enumerate(lexical_ordered, start=1):
        rrf_scores[row_index] += 1.0 / (rrf_k + rank)

    results: list[RetrievedChunk] = []
    for index, (chunk, _embedding) in enumerate(rows):
        vector_score = max(score_matrix[index], default=0.0)
        results.append(
            RetrievedChunk(
                chunk=chunk,
                vector_score=vector_score,
                keyword_score=lexical_scores[index],
            )
        )
    order = sorted(
        range(len(results)),
        key=lambda index: rrf_scores[index],
        reverse=True,
    )
    return [results[index] for index in order[: max(1, top_k)]]
