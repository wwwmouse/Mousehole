# 模块职责：结构优先 + 递归兜底的分块器（RAG 索引的唯一分块入口）。
# 对外函数：
# - split_markdown(pages, *, target, min_chars, hard_cap, overlap, table_page_detector)
# 对外类型：
# - ChunkDraft：切片文本、页码区间、章节路径、结构类型、是否超限。
# 规则：
# - 标题边界必开新块；块不跨章节合并；
# - 表格/代码/公式/表格页是原子块，hard_cap 内不切；
# - 超 hard_cap：表格按行切并重复表头，代码各自闭合围栏，公式不切（oversized）；
# - 普通段落按 target 合并；单段超长按 段落 > 换行 > 句末标点 > 字符数 递归切；
# - 只有字符级兜底才加重叠，结构层不重叠。
from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from app.modules.rag.markdown_blocks import (
    BLOCK_CODE,
    BLOCK_HEADING,
    BLOCK_LIST,
    BLOCK_MATH,
    BLOCK_PARAGRAPH,
    BLOCK_QUOTE,
    BLOCK_RULE,
    BLOCK_TABLE,
    BLOCK_TABLE_PAGE,
    Block,
    looks_like_table_page,
    parse_markdown_pages,
)

_FENCE = chr(96) * 3
_PROSE_TYPES = frozenset(
    {BLOCK_PARAGRAPH, BLOCK_LIST, BLOCK_QUOTE, "mixed"}
)
_PERSISTED_BLOCK_TYPES = frozenset(
    {
        BLOCK_PARAGRAPH,
        BLOCK_LIST,
        BLOCK_TABLE,
        BLOCK_CODE,
        BLOCK_MATH,
        BLOCK_TABLE_PAGE,
        "mixed",
    }
)
_SENTENCE_RE = re.compile(r"(?<=[。！？；!?;])")
_TABLE_CONTINUED = "*(表格续)*"
_CODE_CONTINUED = "*(代码续)*"


def _normalize_block_type(block_type: str) -> str:
    """将块类型归一化到 file_chunks.block_type 约束允许的集合（如 blockquote → paragraph）。"""
    return block_type if block_type in _PERSISTED_BLOCK_TYPES else BLOCK_PARAGRAPH


@dataclass(frozen=True, slots=True)
class ChunkDraft:
    """一个待入库切片；content_hash 用于去重与重索引比较。"""

    chunk_index: int
    page_start: int
    page_end: int
    heading_path: str | None
    block_type: str
    text: str
    char_count: int
    content_hash: str
    oversized: bool = False


@dataclass(slots=True)
class _Piece:
    text: str
    heading_path: str | None
    block_type: str
    page_start: int
    page_end: int
    oversized: bool = False


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _to_drafts(pieces: list[_Piece]) -> list[ChunkDraft]:
    drafts: list[ChunkDraft] = []
    for piece in pieces:
        text = piece.text.strip()
        if not text:
            continue
        drafts.append(
            ChunkDraft(
                chunk_index=len(drafts),
                page_start=piece.page_start,
                page_end=piece.page_end,
                heading_path=piece.heading_path,
                block_type=_normalize_block_type(piece.block_type),
                text=text,
                char_count=len(text),
                content_hash=_content_hash(text),
                oversized=piece.oversized,
            )
        )
    return drafts


def _split_units(text: str, separator: str, is_regex: bool) -> list[str]:
    if is_regex:
        return [unit for unit in _SENTENCE_RE.split(text) if unit]
    parts = text.split(separator)
    if len(parts) <= 1:
        return [text]
    units = [part + separator for part in parts[:-1]]
    if parts[-1]:
        units.append(parts[-1])
    return units


def _hard_cut(text: str, target: int, overlap: int) -> list[str]:
    """字符级兜底：唯一带重叠的一层，避免切断词句后完全丢失上下文。"""
    if overlap >= target:
        overlap = max(0, target // 4)
    pieces: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + target)
        pieces.append(text[start:end])
        if end >= len(text):
            break
        start = max(start + 1, end - overlap)
    return pieces


def _recursive_split(
    text: str, target: int, overlap: int, level: int = 0
) -> list[str]:
    """递归兜底：段落 > 单独换行 > 句末标点 > 字符数。"""
    if len(text) <= target:
        return [text]
    levels: list[tuple[str | None, bool]] = [
        ("\n\n", False),
        ("\n", False),
        (None, True),
    ]
    if level >= len(levels):
        return _hard_cut(text, target, overlap)
    separator, is_regex = levels[level]
    if separator is None:
        units = _split_units(text, "", True)
    else:
        units = _split_units(text, separator, is_regex)
    if len(units) <= 1:
        return _recursive_split(text, target, overlap, level + 1)

    chunks: list[str] = []
    current = ""
    for unit in units:
        if len(unit) > target:
            if current:
                chunks.append(current)
                current = ""
            chunks.extend(_recursive_split(unit, target, overlap, level + 1))
            continue
        if current and len(current) + len(unit) > target:
            chunks.append(current)
            current = unit
        else:
            current += unit
    if current:
        chunks.append(current)
    return chunks


def _pack_rows(
    header: list[str],
    rows: list[str],
    limit: int,
) -> list[list[str]]:
    """按行打包表格，每片都带表头；单行超限时退化为硬切。"""
    pieces: list[list[str]] = []
    current: list[str] = []
    current_size = len("\n".join(header))

    def flush() -> None:
        nonlocal current, current_size
        if current:
            pieces.append(current)
        current = []
        current_size = len("\n".join(header))

    for row in rows:
        if len(row) > limit - current_size and not current:
            # 单行就超过硬上限：只能按字符切，明确标记 oversized。
            pieces.append([row])
            continue
        if current and current_size + len(row) + 1 > limit:
            flush()
        current.append(row)
        current_size += len(row) + 1
    flush()
    return pieces


def _split_atomic(
    block: Block, *, hard_cap: int, table_page_target: int
) -> list[_Piece]:
    text = block.text

    if block.type == BLOCK_TABLE_PAGE:
        # PDF 表格页是“启发式识别的文本行”，按行切分不会破坏真实表格结构；
        # 目标大小接近旧的表格分片配置，保证检索粒度。
        limit = max(200, min(hard_cap, table_page_target))
        if len(text) <= limit:
            return [
                _Piece(
                    text=text,
                    heading_path=block.heading_path,
                    block_type=block.type,
                    page_start=block.page_start,
                    page_end=block.page_end,
                )
            ]
        pieces = []
        for index, group in enumerate(_pack_rows([], text.splitlines(), limit)):
            prefix = "" if index == 0 else _TABLE_CONTINUED + "\n"
            pieces.append(
                _Piece(
                    text=prefix + "\n".join(group),
                    heading_path=block.heading_path,
                    block_type=block.type,
                    page_start=block.page_start,
                    page_end=block.page_end,
                )
            )
        return pieces

    if len(text) <= hard_cap:
        return [
            _Piece(
                text=text,
                heading_path=block.heading_path,
                block_type=block.type,
                page_start=block.page_start,
                page_end=block.page_end,
            )
        ]

    if block.type == BLOCK_MATH:
        # 公式切开会失去语义：整块保留，显式标记超限。
        return [
            _Piece(
                text=text,
                heading_path=block.heading_path,
                block_type=block.type,
                page_start=block.page_start,
                page_end=block.page_end,
                oversized=True,
            )
        ]

    if block.type == BLOCK_TABLE:
        lines = text.splitlines()
        header = lines[:2]
        rows = lines[2:]
        pieces: list[_Piece] = []
        for index, group in enumerate(_pack_rows(header, rows, hard_cap)):
            prefix = "" if index == 0 else _TABLE_CONTINUED + "\n"
            pieces.append(
                _Piece(
                    text=prefix + "\n".join(header + group),
                    heading_path=block.heading_path,
                    block_type=block.type,
                    page_start=block.page_start,
                    page_end=block.page_end,
                )
            )
        return pieces or [
            _Piece(text, block.heading_path, block.type, block.page_start, block.page_end)
        ]

    if block.type == BLOCK_CODE:
        lines = text.splitlines()
        inner = lines[1:-1] if len(lines) >= 2 and lines[0].startswith(_FENCE) else lines
        budget = max(200, hard_cap - 2 * (len(_FENCE) + 1))
        pieces = []
        for index, group in enumerate(_pack_rows([], inner, budget)):
            prefix = "" if index == 0 else _CODE_CONTINUED + "\n"
            pieces.append(
                _Piece(
                    text=prefix + _FENCE + "\n" + "\n".join(group) + "\n" + _FENCE,
                    heading_path=block.heading_path,
                    block_type=block.type,
                    page_start=block.page_start,
                    page_end=block.page_end,
                )
            )
        return pieces

    # 表格页（PDF 文本）与其它原子块：按行切，续块加提示。
    lines = text.splitlines()
    pieces = []
    for index, group in enumerate(_pack_rows([], lines, hard_cap)):
        prefix = "" if index == 0 else _TABLE_CONTINUED + "\n"
        pieces.append(
            _Piece(
                text=prefix + "\n".join(group),
                heading_path=block.heading_path,
                block_type=block.type,
                page_start=block.page_start,
                page_end=block.page_end,
            )
        )
    return pieces


def _merge_short(
    pieces: list[_Piece], *, target: int, min_chars: int
) -> list[_Piece]:
    """把同章节内过短的碎片并入前一块，避免出现无法检索的残句。"""
    if min_chars <= 0:
        return pieces
    merged: list[_Piece] = []
    for piece in pieces:
        previous = merged[-1] if merged else None
        if (
            previous is not None
            and len(piece.text) < min_chars
            and piece.heading_path == previous.heading_path
            # 仅允许同一页内合并：跨页会污染 page_start，导致引用错页。
            and piece.page_start == piece.page_end == previous.page_start
            and previous.page_start == previous.page_end
            and piece.block_type in _PROSE_TYPES
            and previous.block_type in _PROSE_TYPES
            and len(previous.text) + 2 + len(piece.text) <= target
        ):
            previous.text = previous.text + "\n\n" + piece.text
            previous.page_start = min(previous.page_start, piece.page_start)
            previous.page_end = max(previous.page_end, piece.page_end)
            if piece.block_type != previous.block_type:
                previous.block_type = "mixed"
            continue
        merged.append(piece)
    return merged


def split_markdown(
    pages: Iterable[tuple[int, str]],
    *,
    target: int = 800,
    min_chars: int = 200,
    hard_cap: int = 4_000,
    overlap: int = 80,
    table_page_target: int = 900,
    table_page_detector: Callable[[str], bool] | None = looks_like_table_page,
    page_headings: dict[int, str] | None = None,
) -> list[ChunkDraft]:
    """把页级文本切成分片；结构优先，超长段落走递归兜底。"""
    if target <= 0:
        raise ValueError("target 必须大于 0")
    if hard_cap < target:
        raise ValueError("hard_cap 不能小于 target")
    if overlap < 0 or overlap >= target:
        raise ValueError("overlap 必须 >= 0 且小于 target")

    blocks = parse_markdown_pages(
        pages,
        table_page_detector=table_page_detector,
        page_headings=page_headings,
    )
    pieces: list[_Piece] = []
    buffer: list[Block] = []

    def flush() -> None:
        nonlocal buffer
        if not buffer:
            return
        text = "\n\n".join(block.text for block in buffer if block.text).strip()
        if text:
            types = {block.type for block in buffer}
            pieces.append(
                _Piece(
                    text=text,
                    heading_path=buffer[0].heading_path,
                    block_type=next(iter(types)) if len(types) == 1 else "mixed",
                    page_start=min(block.page_start for block in buffer),
                    page_end=max(block.page_end for block in buffer),
                )
            )
        buffer = []

    for block in blocks:
        if block.type in (BLOCK_HEADING, BLOCK_RULE):
            flush()
            continue
        if block.atomic:
            flush()
            pieces.extend(
                _split_atomic(
                    block,
                    hard_cap=hard_cap,
                    table_page_target=table_page_target,
                )
            )
            continue
        if buffer:
            same_section = buffer[0].heading_path == block.heading_path
            # 页码也是结构：跨页不合并，保证 page_start 能准确指向引用页。
            same_page = (
                buffer[-1].page_start == block.page_start
                and buffer[-1].page_end == block.page_end
            )
            buffered = sum(len(item.text) for item in buffer) + 2 * len(buffer)
            if (
                not same_section
                or not same_page
                or buffered + len(block.text) > target
            ):
                flush()
        if len(block.text) > target:
            for text in _recursive_split(block.text, target, overlap):
                pieces.append(
                    _Piece(
                        text=text,
                        heading_path=block.heading_path,
                        block_type=block.type,
                        page_start=block.page_start,
                        page_end=block.page_end,
                    )
                )
            continue
        buffer.append(block)
    flush()

    return _to_drafts(_merge_short(pieces, target=target, min_chars=min_chars))
