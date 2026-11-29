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
    if not file_ids or not query.strip():
        return []
    owns_client = False
    if client is None:
        client = EmbeddingClient()
        owns_client = True
    try:
        query_vector = client.embed_texts([query])[0]
    finally:
        if owns_client:
            client.close()

    model_name = model or client.config.model
    rows = repository.list_chunks_with_embeddings(
        session, file_ids, model=model_name
    )
    results: list[RetrievedChunk] = []
    for chunk, embedding in rows:
        vector_score = _cosine(query_vector, embedding.vector)
        results.append(
            RetrievedChunk(
                chunk=chunk,
                vector_score=vector_score,
                keyword_score=keyword_score(query, chunk.text),
            )
        )
    results.sort(key=lambda item: item.vector_score, reverse=True)
    return results[: max(1, top_k)]
