# 模块职责：RAG 文档分片；把页级文本切成带页码来源的块。
# 对外函数：
# - split_pages(pages, *, chunk_size=900, chunk_overlap=120)：按页切分并保留 page_start/page_end。
# 对外类型：
# - TextChunk：一个可索引文本块及其页码、块序号、字符数。
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass

DEFAULT_CHUNK_SIZE = 900
DEFAULT_CHUNK_OVERLAP = 120

# 中文文档优先按段落/句子切，最后才退到字符级。
CHINESE_SEPARATORS = [
    "\n\n",
    "\n",
    "。",
    "！",
    "？",
    "；",
    "：",
    "，",
    " ",
    "",
]


@dataclass(frozen=True, slots=True)
class TextChunk:
    """一个待索引文本块；页码是后续 Citation 的依据。"""

    chunk_index: int
    page_no: int
    page_start: int
    page_end: int
    text: str
    char_count: int

    def to_dict(self) -> dict:
        return asdict(self)


def _normalize_page_text(text: str) -> str:
    return (
        text.replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\x00", "")
        .strip()
    )


def split_pages(
    pages: Iterable[tuple[int, str]],
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[TextChunk]:
    """按页切分文本。

    LangChain 的 RecursiveCharacterTextSplitter 负责递归分隔；这里额外
    按页调用，确保每个 chunk 不会丢失 page_no。
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size 必须大于 0")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap 必须 >= 0 且小于 chunk_size")

    from langchain_text_splitters import RecursiveCharacterTextSplitter

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
        separators=CHINESE_SEPARATORS,
        keep_separator=True,
        strip_whitespace=True,
    )

    chunks: list[TextChunk] = []
    for page_no, raw_text in pages:
        text = _normalize_page_text(raw_text)
        if not text:
            continue
        for piece in splitter.split_text(text):
            cleaned = piece.strip()
            if not cleaned:
                continue
            chunks.append(
                TextChunk(
                    chunk_index=len(chunks),
                    page_no=page_no,
                    page_start=page_no,
                    page_end=page_no,
                    text=cleaned,
                    char_count=len(cleaned),
                )
            )
    return chunks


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
