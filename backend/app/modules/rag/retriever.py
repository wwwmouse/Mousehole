# 模块职责：RAG 混合召回：按可用文件过滤，并行融合向量余弦召回与词法关键词召回（RRF）。
# 对外函数：
# - retrieve(session, file_ids, query, *, client=None, model=..., top_k=...)：返回候选分片。
from __future__ import annotations

import math
import re
import uuid
from collections.abc import Sequence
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
    rrf_score: float = 0.0


def _vector_norm(vec: Sequence[float]) -> float:
    if not vec:
        return 0.0
    return math.sqrt(math.sumprod(vec, vec))


def _cosine_with_norms(
    a: Sequence[float],
    norm_a: float,
    b: Sequence[float],
    norm_b: float,
) -> float:
    if norm_a == 0.0 or norm_b == 0.0 or len(a) != len(b):
        return 0.0
    return math.sumprod(a, b) / (norm_a * norm_b)


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    return _cosine_with_norms(a, _vector_norm(a), b, _vector_norm(b))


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


@dataclass(frozen=True, slots=True)
class _CompiledLexicalQuery:
    tokens: frozenset[str]
    cjk_grams: frozenset[str]
    cjk_all_bigrams: bool
    fallback_grams: frozenset[str]

    @classmethod
    def compile(cls, query: str) -> _CompiledLexicalQuery:
        q_tokens = frozenset(_tokens(query))
        q_cjk = frozenset(_cjk_bigrams(query))
        if not q_tokens and not q_cjk:
            return cls(
                tokens=frozenset(),
                cjk_grams=frozenset(),
                cjk_all_bigrams=False,
                fallback_grams=frozenset(_bigrams(query)),
            )
        return cls(
            tokens=q_tokens,
            cjk_grams=q_cjk,
            cjk_all_bigrams=bool(q_cjk) and all(len(g) == 2 for g in q_cjk),
            fallback_grams=frozenset(),
        )

    def score(self, text: str) -> float:
        if not self.tokens and not self.cjk_grams:
            if not self.fallback_grams:
                return 0.0
            return len(self.fallback_grams & _bigrams(text)) / len(self.fallback_grams)

        parts: list[float] = []
        if self.tokens:
            t_tokens = _tokens(text)
            parts.append(len(self.tokens & t_tokens) / len(self.tokens))
        if self.cjk_grams:
            if self.cjk_all_bigrams:
                hits = sum(1 for gram in self.cjk_grams if gram in text)
                parts.append(hits / len(self.cjk_grams))
            else:
                t_cjk = _cjk_bigrams(text)
                parts.append(len(self.cjk_grams & t_cjk) / len(self.cjk_grams))
        return sum(parts) / len(parts)


def keyword_score(query: str, text: str) -> float:
    """中英文混合词法分：精确字母数字词元匹配 + 中文字符 bigram 命中率。"""
    return _CompiledLexicalQuery.compile(query).score(text)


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
    # 1) 预计算 query 与分片模长并使用 C 层 math.sumprod，避免重复开方与 Python 逐元素循环；
    # 2) 多 query 的向量子榜单总权重归一为 1.0，避免多子查询稀释独立词法召回通道；
    # 3) 透传 rrf_score 给下游 reranker，避免 RRF 排名共识被线性加权推翻。
    query_norms = [_vector_norm(query_vector) for query_vector in query_vectors]
    score_matrix: list[list[float]] = []
    for _chunk, embedding in rows:
        chunk_vec = embedding.vector
        chunk_norm = _vector_norm(chunk_vec)
        score_matrix.append(
            [
                _cosine_with_norms(query_vector, query_norm, chunk_vec, chunk_norm)
                for query_vector, query_norm in zip(
                    query_vectors, query_norms, strict=True
                )
            ]
        )
    compiled_queries = [_CompiledLexicalQuery.compile(query) for query in cleaned]
    lexical_scores: list[float] = []
    for chunk, _embedding in rows:
        haystack = (
            f"{chunk.heading_path} {chunk.text}"
            if chunk.heading_path
            else chunk.text
        )
        lexical_scores.append(
            max((compiled.score(haystack) for compiled in compiled_queries), default=0.0)
        )
    rrf_scores = [0.0] * len(rows)
    vector_weight = 1.0 / len(query_vectors)
    per_query_orders: list[list[int]] = []
    for query_index in range(len(query_vectors)):
        ordered = sorted(
            range(len(rows)),
            key=lambda row_index: score_matrix[row_index][query_index],
            reverse=True,
        )
        per_query_orders.append(ordered)
        for rank, row_index in enumerate(ordered, start=1):
            rrf_scores[row_index] += vector_weight / (rrf_k + rank)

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
                rrf_score=rrf_scores[index],
            )
        )
    limit = max(1, top_k)
    order = sorted(
        range(len(results)),
        key=lambda index: rrf_scores[index],
        reverse=True,
    )
    if len(per_query_orders) > 1 and limit >= len(per_query_orders):
        # 多跳/对比查询配额保护：确保每个子查询至少有 min_per_query 条高分切片入围。
        min_per_query = max(2, limit // (len(per_query_orders) * 2))
        chosen: set[int] = set()
        for q_order in per_query_orders:
            for row_index in q_order[:min_per_query]:
                if len(chosen) >= limit:
                    break
                chosen.add(row_index)
        for row_index in order:
            if len(chosen) >= limit:
                break
            chosen.add(row_index)
        final_order = sorted(chosen, key=lambda index: rrf_scores[index], reverse=True)
        return [results[index] for index in final_order[:limit]]
    return [results[index] for index in order[:limit]]


def retrieve_lexical(
    session: Session,
    file_ids: list[uuid.UUID],
    queries: list[str],
    *,
    top_k: int = 20,
) -> list[RetrievedChunk]:
    """纯词法兜底检索：Embedding 不可用时仍支持跨文档关键词快查。"""
    cleaned = [query.strip() for query in queries if query.strip()]
    if not file_ids or not cleaned:
        return []
    chunks = repository.list_chunks_for_files(session, file_ids)
    if not chunks:
        return []
    compiled_queries = [_CompiledLexicalQuery.compile(query) for query in cleaned]
    scored: list[RetrievedChunk] = []
    for chunk in chunks:
        haystack = (
            f"{chunk.heading_path} {chunk.text}"
            if chunk.heading_path
            else chunk.text
        )
        score = max((compiled.score(haystack) for compiled in compiled_queries), default=0.0)
        if score <= 0.0:
            continue
        scored.append(
            RetrievedChunk(
                chunk=chunk,
                vector_score=0.0,
                keyword_score=score,
                rrf_score=score,
            )
        )
    scored.sort(key=lambda item: item.keyword_score, reverse=True)
    return scored[: max(1, top_k)]
