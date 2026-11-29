# 模块职责：从模型回答中提取并校验引用。
# 对外函数：
# - extract_citations(content, file_context)：支持 [S1] 片段编号和 [文件名 p.N] 页码引用。
from __future__ import annotations

import re

from app.modules.conversation.chat_context import ChatFileContext

_CITATION_RE = re.compile(r"\[([^\[\]\n]{1,300}?)\s+p\.(\d+)\]")
_SOURCE_RE = re.compile(r"\[(S\d+)\]")


def _base_citation(source: dict) -> dict:
    citation = {
        "file_id": source["file_id"],
        "filename": source["filename"],
        "page_no": int(source["page_no"]),
    }
    if source.get("source_id"):
        citation["source_id"] = source["source_id"]
    if source.get("chunk_id"):
        citation["chunk_id"] = source["chunk_id"]
    return citation


def extract_citations(
    content: str, file_context: ChatFileContext | None
) -> list[dict]:
    """只保留上下文真实存在的来源。"""
    if file_context is None or not file_context.citations:
        return []

    by_name: dict[str, list[dict]] = {}
    by_source: dict[str, dict] = {}
    for source in file_context.citations:
        filename = str(source.get("filename", ""))
        by_name.setdefault(filename.casefold(), []).append(source)
        basename = filename.replace("\\", "/").rsplit("/", 1)[-1]
        by_name.setdefault(basename.casefold(), []).append(source)
        source_id = str(source.get("source_id") or "")
        if source_id:
            by_source[source_id.casefold()] = source

    result: list[dict] = []

    for match in _SOURCE_RE.finditer(content):
        source = by_source.get(match.group(1).casefold())
        if source is None:
            continue
        citation = _base_citation(source)
        if citation not in result:
            result.append(citation)

    for match in _CITATION_RE.finditer(content):
        name = match.group(1).strip().casefold()
        page_no = int(match.group(2))
        for source in by_name.get(name, []):
            if int(source["page_no"]) != page_no:
                continue
            citation = _base_citation(source)
            if citation not in result:
                result.append(citation)
            break
    return result
