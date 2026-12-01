# 模块职责：RAG 轻量重排：融合向量分与关键词分，去重并保留 TopK。
# 对外函数：
# - rerank(candidates, *, top_k=20)：返回排序后的候选。
#   注意：Chat 实际传入 settings.rag_rerank_top_k，不依赖该默认值。
from __future__ import annotations

from app.modules.rag.retriever import RetrievedChunk


def rerank(
    candidates: list[RetrievedChunk], *, top_k: int = 20
) -> list[RetrievedChunk]:
    scored: list[tuple[float, RetrievedChunk]] = []
    for item in candidates:
        score = 0.75 * item.vector_score + 0.25 * item.keyword_score
        # 人工 QA 补丁是小样本高价值内容：给一个小幅加权，保证能被召回。
        if getattr(item.chunk, "chunk_kind", "auto") == "qa":
            score += 0.05
        scored.append((score, item))
    scored.sort(key=lambda pair: pair[0], reverse=True)

    result: list[RetrievedChunk] = []
    seen: set[tuple[object, str]] = set()
    for _, item in scored:
        # 同文件同文本的重复块只保留一个。
        key = (item.chunk.file_id, item.chunk.content_hash)
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
        if len(result) >= max(1, top_k):
            break
    return result
