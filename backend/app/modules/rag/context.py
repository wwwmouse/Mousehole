# 模块职责：把 RAG 召回+重排结果组装成 Chat 文件上下文和 Citation 来源。
# 对外函数：
# - build_chat_context(session, file_ids, query, *, budget_tokens=..., client=None)：返回带 [S1] 来源的 ChatFileContext。
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.context.builder import estimate_tokens
from app.modules.file.models import File
from app.modules.rag.reranker import rerank
from app.modules.rag.retriever import retrieve


def _source_header(
    source_id: str, filename: str, page_start: int, page_end: int
) -> str:
    if page_start == page_end:
        page = f"第 {page_start} 页"
    else:
        page = f"第 {page_start}-{page_end} 页"
    return f"[{source_id}] {filename} {page}"


def build_chat_context(
    session: Session,
    file_ids: list[uuid.UUID],
    query: str,
    *,
    budget_tokens: int | None = None,
    client=None,
):
    """返回 ChatFileContext；没有可用结果时返回 None。"""
    from app.modules.conversation.chat_context import ChatFileContext

    settings = get_settings()
    budget = (
        budget_tokens
        if budget_tokens is not None
        else settings.rag_context_budget_tokens
    )
    candidates = retrieve(
        session,
        file_ids,
        query,
        client=client,
        model=client.config.model if client is not None else None,
        top_k=settings.rag_recall_top_k,
    )
    if not candidates:
        return None
    selected = rerank(candidates, top_k=settings.rag_rerank_top_k)
    if not selected:
        return None

    file_rows: dict[uuid.UUID, File] = {}
    for item in selected:
        if item.chunk.file_id not in file_rows:
            file_row = session.get(File, item.chunk.file_id)
            if file_row is not None:
                file_rows[item.chunk.file_id] = file_row

    lines = [
        "## 检索到的资料片段",
        "以下片段来自当前 Task 可用文件。回答时只能引用片段编号 [S1]、[S2]；"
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
        header = _source_header(
            source_id,
            file_row.filename,
            item.chunk.page_start,
            item.chunk.page_end,
        )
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
    )
