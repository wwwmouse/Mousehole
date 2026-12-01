# 模块职责：RAG 分片兼容入口；新管线在 structure_chunker（结构优先 + 递归兜底）。
# 对外函数：
# - split_pages(pages, *, chunk_size, chunk_overlap, table_chunk_size)：兼容旧签名。
# - split_documents(pages, ...)：与 split_pages 等价。
# 对外类型：
# - TextChunk：旧签名使用的切片结构（page_no 取 page_start）。
# 说明：新代码请直接使用 structure_chunker.split_markdown 以获得 heading_path
# 与 block_type；这个模块只保留给旧调用方与回归测试。
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass

from app.modules.rag.structure_chunker import split_markdown

DEFAULT_CHUNK_SIZE = 800
DEFAULT_CHUNK_OVERLAP = 120
DEFAULT_TABLE_CHUNK_SIZE = 1_800


@dataclass(frozen=True, slots=True)
class TextChunk:
    """兼容切片：页码只在单页内，跨页块用 page_start/page_end 表示。"""

    chunk_index: int
    page_no: int
    page_start: int
    page_end: int
    text: str
    char_count: int

    def to_dict(self) -> dict:
        return asdict(self)


def split_pages(
    pages: Iterable[tuple[int, str]],
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
    table_chunk_size: int = DEFAULT_TABLE_CHUNK_SIZE,
) -> list[TextChunk]:
    """按页切分文本（旧签名）：结构优先，超长段落递归兜底。"""
    if chunk_size <= 0:
        raise ValueError("chunk_size 必须大于 0")
    if table_chunk_size <= 0:
        raise ValueError("table_chunk_size 必须大于 0")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap 必须 >= 0 且小于 chunk_size")

    drafts = split_markdown(
        pages,
        target=chunk_size,
        min_chars=0,
        hard_cap=max(chunk_size, table_chunk_size),
        overlap=chunk_overlap,
        table_page_target=max(chunk_size, table_chunk_size),
    )
    return [
        TextChunk(
            chunk_index=draft.chunk_index,
            page_no=draft.page_start,
            page_start=draft.page_start,
            page_end=draft.page_end,
            text=draft.text,
            char_count=draft.char_count,
        )
        for draft in drafts
    ]


def split_documents(
    pages: Sequence[tuple[int, str]],
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[TextChunk]:
    """显式保留 Sequence 接口，便于在 API 层传入已加载的页列表。"""
    return split_pages(
        pages, chunk_size=chunk_size, chunk_overlap=chunk_overlap
    )
