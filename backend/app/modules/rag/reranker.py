# 模块职责：RAG 轻量重排：保留 RRF 融合排序共识，对人工 QA 补丁按比例小幅提权并去重。
# 对外函数：
# - rerank(candidates, *, top_k=20)：返回排序并去重后的候选。
#   注意：Chat 实际传入 settings.rag_rerank_top_k，不依赖该默认值。
from __future__ import annotations

from app.modules.rag.retriever import RetrievedChunk

# RRF 路径按比例提权（15%）：同档或相近排名下优先人工 QA 补丁，但不会让无关低分 QA 淹没 Top-1。
QA_RRF_BOOST_FACTOR = 1.15
# 未携带 rrf_score 的旧调用方兜底加权（保持历史兼容）。
LEGACY_QA_BOOST = 0.05


def rerank(
    candidates: list[RetrievedChunk], *, top_k: int = 20
) -> list[RetrievedChunk]:
    use_rrf = any(item.rrf_score > 0.0 for item in candidates)
    scored: list[tuple[float, RetrievedChunk]] = []
    for item in candidates:
        is_qa = getattr(item.chunk, "chunk_kind", "auto") == "qa"
        if use_rrf:
            score = item.rrf_score * (QA_RRF_BOOST_FACTOR if is_qa else 1.0)
        else:
            score = 0.75 * item.vector_score + 0.25 * item.keyword_score
            if is_qa:
                score += LEGACY_QA_BOOST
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
