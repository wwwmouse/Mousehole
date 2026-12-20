# 模块职责：把 RAG 召回+重排结果组装成 Chat 文件上下文和 Citation 来源。
# 对外函数：
# - build_chat_context(session, file_ids, query, *, budget_tokens=..., client=None)：返回带 [S1] 来源的 ChatFileContext。
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.context.builder import estimate_tokens
from app.modules.file.models import File
from app.modules.rag import repository
from app.modules.rag.reranker import rerank
from app.modules.rag.retriever import (
    RetrievedChunk,
    keyword_score,
    retrieve_many,
)


def _expand_neighbors(
    session: Session,
    selected: list[RetrievedChunk],
    query: str,
    *,
    window: int,
    max_extra: int,
) -> list[RetrievedChunk]:
    """把命中页附近的块插入上下文；主要服务课程表/跨页问题。"""
    if window <= 0 or max_extra <= 0:
        return selected
    result: list[RetrievedChunk] = []
    seen: set[uuid.UUID] = set()
    extra = 0
    for item in selected:
        if item.chunk.id not in seen:
            seen.add(item.chunk.id)
            result.append(item)
        if extra >= max_extra:
            continue
        for neighbor in repository.list_page_window_chunks(
            session,
            item.chunk.file_id,
            page_start=item.chunk.page_start,
            page_end=item.chunk.page_end,
            window=window,
        ):
            if extra >= max_extra:
                break
            if neighbor.id in seen:
                continue
            seen.add(neighbor.id)
            extra += 1
            result.append(
                RetrievedChunk(
                    chunk=neighbor,
                    vector_score=item.vector_score * 0.85,
                    keyword_score=keyword_score(query, neighbor.text),
                    rrf_score=item.rrf_score * 0.85,
                )
            )
            # 每个命中块只带一个邻页，避免单一页占满扩展名额。
            break
    return result


def _source_header(source_id: str, filename: str, chunk) -> str:
    """片段标题：编号 + 文件名 +（章节路径）+ 页码。

    Word/Excel 没有真实页码（page_start 恒为 1），此时章节路径才是可核对的
    定位信息，必须出现在上下文与 citation 里。
    """
    if chunk.page_start == chunk.page_end:
        page = f"第 {chunk.page_start} 页"
    else:
        page = f"第 {chunk.page_start}-{chunk.page_end} 页"
    heading = f" · {chunk.heading_path}" if chunk.heading_path else ""
    label = "[人工补丁] " if chunk.chunk_kind == "qa" else ""
    return f"[{source_id}] {label}{filename}{heading} {page}"


def build_chat_context(
    session: Session,
    file_ids: list[uuid.UUID],
    query: str,
    *,
    budget_tokens: int | None = None,
    client=None,
    candidates: list[RetrievedChunk] | None = None,
    queries: list[str] | None = None,
    recall_top_k: int | None = None,
    rerank_top_k: int | None = None,
    expand_neighbors: bool = True,
):
    """返回 ChatFileContext；没有可用结果时返回 None。"""
    from app.modules.conversation.chat_context import ChatFileContext

    settings = get_settings()
    budget = (
        budget_tokens
        if budget_tokens is not None
        else settings.rag_context_budget_tokens
    )
    if candidates is None:
        query_list = queries or [query]
        candidates = retrieve_many(
            session,
            file_ids,
            query_list,
            client=client,
            model=client.config.model if client is not None else None,
            top_k=recall_top_k or settings.rag_recall_top_k,
            rrf_k=settings.rag_rrf_k,
        )
    if not candidates:
        return None
    selected = rerank(
        candidates,
        top_k=rerank_top_k or settings.rag_rerank_top_k,
    )
    if not selected:
        return None
    if expand_neighbors:
        selected = _expand_neighbors(
            session,
            selected,
            query,
            window=settings.rag_page_window,
            max_extra=settings.rag_neighbor_max_chunks,
        )

    file_rows: dict[uuid.UUID, File] = {}
    for item in selected:
        if item.chunk.file_id not in file_rows:
            file_row = session.get(File, item.chunk.file_id)
            if file_row is not None:
                file_rows[item.chunk.file_id] = file_row

    lines = [
        "## 检索到的资料片段",
        "以下片段来自当前 Task 可用文件。回答时只能引用片段编号 [S1]、[S2]；"
        "片段标题已给出文件名和页码，不要自行改写页码；"
        "片段没有覆盖的事实不要编造来源。",
    ]
    citations: list[dict] = []
    files: list[dict] = []
    used_tokens = 0
    source_index = 0

    for item in selected:
        file_row = file_rows.get(item.chunk.file_id)
        if file_row is None:
            continue
        source_index += 1
        source_id = f"S{source_index}"
        header = _source_header(source_id, file_row.filename, item.chunk)
        block = f"{header}\n{item.chunk.text}"
        tokens = estimate_tokens(block)
        if used_tokens + tokens > budget and source_index > 1:
            break
        used_tokens += tokens
        lines.append(block)
        citations.append(
            {
                "source_id": source_id,
                "chunk_id": str(item.chunk.id),
                "file_id": str(file_row.id),
                "filename": file_row.filename,
                "page_no": item.chunk.page_start,
                "page_start": item.chunk.page_start,
                "page_end": item.chunk.page_end,
                # 非分页文档靠章节路径定位；人工补丁切片要在 UI 上可区分。
                "heading_path": item.chunk.heading_path,
                "chunk_kind": item.chunk.chunk_kind,
            }
        )
        files.append(
            {
                "file_id": str(file_row.id),
                "filename": file_row.filename,
                "source": "rag",
                "status": "included",
            }
        )

    if not citations:
        return None
    return ChatFileContext(
        text="\n\n".join(lines),
        files=files,
        citations=citations,
        # 来源路径标记：本轮上下文来自检索片段，而不是文件全文。
        kind="rag",
    )


def build_full_chunks_context(
    session: Session,
    file_ids: list[uuid.UUID],
    *,
    budget_tokens: int | None = None,
):
    """小文档已索引时按原文顺序全量注入切片，兼顾全文无损与 [S1] 引用。"""
    from app.modules.conversation.chat_context import ChatFileContext

    if not file_ids:
        return None
    settings = get_settings()
    budget = (
        budget_tokens
        if budget_tokens is not None
        else settings.rag_context_budget_tokens
    )

    unique_ids: list[uuid.UUID] = []
    seen_ids: set[uuid.UUID] = set()
    for fid in file_ids:
        if fid not in seen_ids:
            seen_ids.add(fid)
            unique_ids.append(fid)

    lines = [
        "## 文档全文切片（按原文顺序）",
        "以下片段涵盖当前 Task 资料的完整内容。回答使用其中事实时，"
        "必须在句末引用对应片段编号（如 [S1]、[S2]）；"
        "片段标题已给出文件名、章节与页码，不要自行改写；"
        "片段没有覆盖的事实不要编造来源。",
    ]
    citations: list[dict] = []
    files: list[dict] = []
    used_tokens = 0
    source_index = 0
    budget_exhausted = False

    for fid in unique_ids:
        if budget_exhausted:
            break
        file_row = session.get(File, fid)
        if file_row is None:
            continue
        chunks = repository.list_chunks(session, fid)
        if not chunks:
            continue

        file_included = False
        file_truncated = False
        for chunk in chunks:
            next_index = source_index + 1
            source_id = f"S{next_index}"
            header = _source_header(source_id, file_row.filename, chunk)
            block = f"{header}\n{chunk.text}"
            tokens = estimate_tokens(block)
            if used_tokens + tokens > budget and next_index > 1:
                file_truncated = True
                budget_exhausted = True
                break
            source_index = next_index
            used_tokens += tokens
            file_included = True
            lines.append(block)
            citations.append(
                {
                    "source_id": source_id,
                    "chunk_id": str(chunk.id),
                    "file_id": str(file_row.id),
                    "filename": file_row.filename,
                    "page_no": chunk.page_start,
                    "page_start": chunk.page_start,
                    "page_end": chunk.page_end,
                    "heading_path": chunk.heading_path,
                    "chunk_kind": chunk.chunk_kind,
                }
            )
        if file_included:
            files.append(
                {
                    "file_id": str(file_row.id),
                    "filename": file_row.filename,
                    "source": "rag",
                    "status": "included",
                    "truncated": file_truncated,
                }
            )

    if budget_exhausted:
        lines.append("（超出本次对话文件预算，其余切片未展开）")

    if not citations:
        return None
    return ChatFileContext(
        text="\n\n".join(lines),
        files=files,
        citations=citations,
        kind="full_chunks",
    )
