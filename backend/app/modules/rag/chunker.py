# 模块职责：RAG 文档分片；把页级文本切成带页码来源的块。
# 对外函数：
# - split_pages(pages, *, chunk_size=900, chunk_overlap=120)：按页切分并保留 page_start/page_end。
# 对外类型：
# - TextChunk：一个可索引文本块及其页码、块序号、字符数。
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
import re

DEFAULT_CHUNK_SIZE = 900
DEFAULT_CHUNK_OVERLAP = 120
DEFAULT_TABLE_CHUNK_SIZE = 1_800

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

_COURSE_CODE_RE = re.compile(r"\b[A-Z]{2}\d{6}\b")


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


def _looks_like_table(text: str) -> bool:
    """识别课程表/多列表格页，避免 900 字切散课程行。"""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) < 5:
        return False
    code_lines = sum(1 for line in lines if _COURSE_CODE_RE.search(line))
    if code_lines >= 2:
        return True
    tab_lines = sum(1 for line in lines if "\t" in line)
    if tab_lines >= 3:
        return True
    # PDF 文本没有 \t 时，多列通常表现为一行里多个 2+ 空格分段。
    multi_column = sum(
        1 for line in lines if len(re.findall(r"\s{2,}", line)) >= 2
    )
    return multi_column >= max(3, len(lines) // 3)


def split_pages(
    pages: Iterable[tuple[int, str]],
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
    table_chunk_size: int = DEFAULT_TABLE_CHUNK_SIZE,
) -> list[TextChunk]:
    """按页切分文本。

    LangChain 的 RecursiveCharacterTextSplitter 负责递归分隔；这里额外
    按页调用，确保每个 chunk 不会丢失 page_no。课程表页使用更大的块，
    避免同一门课的课程名/学分/学期被拆到多个块。
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size 必须大于 0")
    if table_chunk_size <= 0:
        raise ValueError("table_chunk_size 必须大于 0")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap 必须 >= 0 且小于 chunk_size")

    from langchain_text_splitters import RecursiveCharacterTextSplitter

    default_splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
        separators=CHINESE_SEPARATORS,
        keep_separator=True,
        strip_whitespace=True,
    )
    table_splitter = RecursiveCharacterTextSplitter(
        chunk_size=max(chunk_size, table_chunk_size),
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
        splitter = (
            table_splitter if _looks_like_table(text) else default_splitter
        )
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
