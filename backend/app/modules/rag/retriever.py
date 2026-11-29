# 模块职责：RAG 向量召回：按可用文件过滤，计算 query 与分片 embedding 的余弦相似度。
# 对外函数：
# - retrieve(session, file_ids, query, *, client=None, model=..., top_k=...)：返回候选分片。
from __future__ import annotations

import math
import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.modules.rag import repository
from app.modules.rag.embeddings import EmbeddingClient
from app.modules.rag.models import FileChunk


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


def keyword_score(query: str, text: str) -> float:
    """中文场景的轻量关键词分：query 字符 bigram 命中率。"""
    q = _bigrams(query)
    if not q:
        return 0.0
    t = _bigrams(text)
    return len(q & t) / len(q)


def retrieve(
    session: Session,
    file_ids: list[uuid.UUID],
    query: str,
    *,
    client: EmbeddingClient | None = None,
    model: str | None = None,
    top_k: int = 20,
) -> list[RetrievedChunk]:
    return retrieve_many(
        session,
        file_ids,
        [query],
        client=client,
        model=model,
        top_k=top_k,
    )


def retrieve_many(
    session: Session,
    file_ids: list[uuid.UUID],
    queries: list[str],
    *,
    client: EmbeddingClient | None = None,
    model: str | None = None,
    top_k: int = 20,
) -> list[RetrievedChunk]:
    """多 query 召回：取每个分片在所有 query 下的最高分。

    用于“比较多个专业/多个条件”的问题，避免单个 query 只偏向其中一个专业。
    """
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

    # 每个 query 先排序，再用 RRF 融合；比较多个专业时，避免某个
    # query 的语义偏向把另一个专业的有效页挤出结果。
    score_matrix = [
        [
            _cosine(query_vector, embedding.vector)
            for query_vector in query_vectors
        ]
        for _chunk, embedding in rows
    ]
    rrf_scores = [0.0] * len(rows)
    for query_index in range(len(query_vectors)):
        ordered = sorted(
            range(len(rows)),
            key=lambda row_index: score_matrix[row_index][query_index],
            reverse=True,
        )
        for rank, row_index in enumerate(ordered, start=1):
            rrf_scores[row_index] += 1.0 / (60 + rank)

    results: list[RetrievedChunk] = []
    for index, (chunk, _embedding) in enumerate(rows):
        vector_score = max(score_matrix[index], default=0.0)
        keyword = max(
            (keyword_score(query, chunk.text) for query in cleaned),
            default=0.0,
        )
        results.append(
            RetrievedChunk(
                chunk=chunk,
                vector_score=vector_score,
                keyword_score=keyword,
            )
        )
    order = sorted(
        range(len(results)),
        key=lambda index: rrf_scores[index],
        reverse=True,
    )
    return [results[index] for index in order[: max(1, top_k)]]
