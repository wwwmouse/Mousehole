# 模块职责：把 Markdown（或 PDF 页文本）解析成带结构信息的块。
# 对外函数：
# - parse_markdown_pages(pages, *, table_page_detector=None)：按页解析出 Block 列表。
# - looks_like_table_page(text)：PDF 页文本的表格页启发式（保持旧行为）。
# 对外类型：
# - Block：块类型、文本、页码区间、标题层级与章节路径、是否原子块。
# 规则：
# - 代码块/表格/公式是原子块：分块器不得在内部截断；
# - 标题层级维护 heading_path（如「第2章 > 2.1 培养目标」），跨页保持；
# - 页码来自输入页号，跨页块保留 page_start/page_end。
from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass

BLOCK_HEADING = "heading"
BLOCK_PARAGRAPH = "paragraph"
BLOCK_LIST = "list"
BLOCK_TABLE = "table"
BLOCK_CODE = "code"
BLOCK_MATH = "math"
BLOCK_QUOTE = "blockquote"
BLOCK_RULE = "hr"
BLOCK_TABLE_PAGE = "table_page"

ATOMIC_TYPES = frozenset({BLOCK_TABLE, BLOCK_CODE, BLOCK_MATH, BLOCK_TABLE_PAGE})

# 反引号用 chr(96) 生成，避免源码里出现三重反引号。
_FENCE = chr(96) * 3
_FENCE_RE = re.compile(r"^\s*(" + _FENCE + r"|~{3,})(.*)$")
_HEADING_RE = re.compile(r"^\s*(#{1,6})\s+(.*?)\s*$")
_RULE_RE = re.compile(r"^\s*([-*_])(?:\s*\1){2,}\s*$")
_LIST_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_TABLE_LINE_RE = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?[\s:|-]+\|[\s:|-]*$")
_MATH_RE = re.compile(r"^\s*\$\$")
_COURSE_CODE_RE = re.compile(r"\b[A-Z]{2}\d{6}\b")
_PLAIN_CHAPTER_RE = re.compile(
    r"^\s*(?:第[一二三四五六七八九十百零\d]+[章节篇]\s*\S{1,40}|[“\"《][^”\"》\n]{2,36}[”\"》]专业培养方案)\s*$"
)
_PLAIN_SECTION_RE = re.compile(
    r"^\s*[一二三四五六七八九十]+、\s*\S{1,36}\s*$"
)
_TABLE_PAGE_KEY = "\x00table_page_"


@dataclass(frozen=True, slots=True)
class Block:
    """一个 Markdown 结构块；heading 块自身不进切片，只做边界与路径。"""

    type: str
    text: str
    page_start: int
    page_end: int
    level: int = 0
    heading_path: str | None = None
    atomic: bool = False


def looks_like_table_page(text: str) -> bool:
    """PDF 文本页的表格启发式：课程代码、制表符或多列空白。"""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) < 5:
        return False
    code_lines = sum(1 for line in lines if _COURSE_CODE_RE.search(line))
    if code_lines >= 2:
        return True
    tab_lines = sum(1 for line in lines if "\t" in line)
    if tab_lines >= 3:
        return True
    multi_column = sum(
        1 for line in lines if len(re.findall(r"\s{2,}", line)) >= 2
    )
    return multi_column >= max(3, len(lines) // 3)


def _heading_path(stack: list[tuple[int, str]], level: int, text: str) -> str:
    while stack and stack[-1][0] >= level:
        stack.pop()
    stack.append((level, text))
    return " > ".join(item for _, item in stack)


def _is_table_start(entries: list[tuple[str, int]], index: int) -> bool:
    if index + 1 >= len(entries):
        return False
    current, _ = entries[index]
    separator, _ = entries[index + 1]
    return bool(
        _TABLE_LINE_RE.match(current)
        and _TABLE_SEP_RE.match(separator)
        and "-" in separator
    )


def _collect(
    entries: list[tuple[str, int]], start: int, accept: Callable[[str], bool]
) -> tuple[list[tuple[str, int]], int]:
    index = start
    collected: list[tuple[str, int]] = []
    while index < len(entries) and accept(entries[index][0]):
        collected.append(entries[index])
        index += 1
    return collected, index


def _join(collected: list[tuple[str, int]]) -> str:
    return "\n".join(line for line, _ in collected).strip()


def _page_span(collected: list[tuple[str, int]]) -> tuple[int, int]:
    pages = [page for _, page in collected]
    return min(pages), max(pages)


def parse_markdown_pages(
    pages: Iterable[tuple[int, str]],
    *,
    table_page_detector: Callable[[str], bool] | None = None,
    page_headings: dict[int, str] | None = None,
) -> list[Block]:
    """把页级文本解析成结构块；页之间插入空行强制段落边界，支持 TOC 与纯文本章节跨页继承。"""
    entries: list[tuple[str, int]] = []
    table_pages: dict[str, str] = {}
    for page_no, text in pages:
        normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
        if not normalized.strip():
            continue
        if table_page_detector is not None and table_page_detector(normalized):
            key = f"{_TABLE_PAGE_KEY}{page_no}_{len(table_pages)}"
            table_pages[key] = normalized
            entries.append((key, page_no))
            continue
        for line in normalized.split("\n"):
            entries.append((line, page_no))
        entries.append(("", page_no))

    blocks: list[Block] = []
    heading_stack: list[tuple[int, str]] = []
    current_path: str | None = None
    last_page_no: int | None = None
    paragraph: list[tuple[str, int]] = []

    def apply_page_heading(page_no: int) -> None:
        nonlocal current_path, last_page_no
        if page_no == last_page_no:
            return
        last_page_no = page_no
        if page_headings and page_headings.get(page_no):
            current_path = page_headings[page_no].strip()
            heading_stack.clear()
            parts = [p.strip() for p in current_path.split(">") if p.strip()]
            for lvl, part in enumerate(parts, start=1):
                heading_stack.append((lvl, part))

    def flush_paragraph() -> None:
        nonlocal paragraph
        text = _join(paragraph)
        if text:
            start, end = _page_span(paragraph)
            blocks.append(
                Block(
                    type=BLOCK_PARAGRAPH,
                    text=text,
                    page_start=start,
                    page_end=end,
                    heading_path=current_path,
                )
            )
        paragraph = []

    index = 0
    while index < len(entries):
        line, page_no = entries[index]
        stripped = line.strip()
        if page_no != last_page_no:
            if page_headings and page_headings.get(page_no):
                flush_paragraph()
            apply_page_heading(page_no)

        if line in table_pages:
            flush_paragraph()
            blocks.append(
                Block(
                    type=BLOCK_TABLE_PAGE,
                    text=table_pages[line],
                    page_start=page_no,
                    page_end=page_no,
                    heading_path=current_path,
                    atomic=True,
                )
            )
            index += 1
            continue

        if not stripped:
            flush_paragraph()
            index += 1
            continue

        fence = _FENCE_RE.match(line)
        if fence:
            flush_paragraph()
            marker = fence.group(1)
            collected = [entries[index]]
            index += 1
            while index < len(entries):
                candidate = entries[index][0].strip()
                collected.append(entries[index])
                index += 1
                if (
                    candidate.startswith(marker[0] * 3)
                    and candidate.strip(marker[0]) == ""
                ):
                    break
            start, end = _page_span(collected)
            blocks.append(
                Block(
                    type=BLOCK_CODE,
                    text=_join(collected),
                    page_start=start,
                    page_end=end,
                    heading_path=current_path,
                    atomic=True,
                )
            )
            continue

        if _MATH_RE.match(line):
            flush_paragraph()
            collected = [entries[index]]
            index += 1
            if stripped.count("$$") < 2:
                while index < len(entries):
                    collected.append(entries[index])
                    done = "$$" in entries[index][0]
                    index += 1
                    if done:
                        break
            start, end = _page_span(collected)
            blocks.append(
                Block(
                    type=BLOCK_MATH,
                    text=_join(collected),
                    page_start=start,
                    page_end=end,
                    heading_path=current_path,
                    atomic=True,
                )
            )
            continue

        if _is_table_start(entries, index):
            flush_paragraph()
            rows, next_index = _collect(
                entries,
                index + 2,
                lambda value: bool(_TABLE_LINE_RE.match(value)),
            )
            collected = entries[index : index + 2] + rows
            index = next_index
            start, end = _page_span(collected)
            blocks.append(
                Block(
                    type=BLOCK_TABLE,
                    text=_join(collected),
                    page_start=start,
                    page_end=end,
                    heading_path=current_path,
                    atomic=True,
                )
            )
            continue

        heading = _HEADING_RE.match(line)
        if heading:
            flush_paragraph()
            level = len(heading.group(1))
            title = heading.group(2).strip()
            current_path = _heading_path(heading_stack, level, title)
            blocks.append(
                Block(
                    type=BLOCK_HEADING,
                    text=title,
                    page_start=page_no,
                    page_end=page_no,
                    level=level,
                    heading_path=current_path,
                )
            )
            index += 1
            continue

        if (
            not (page_headings and page_headings.get(page_no))
            and not stripped.startswith("|")
            and len(stripped) <= 44
        ):
            if _PLAIN_CHAPTER_RE.match(stripped):
                flush_paragraph()
                current_path = _heading_path(heading_stack, 1, stripped)
                blocks.append(
                    Block(
                        type=BLOCK_HEADING,
                        text=stripped,
                        page_start=page_no,
                        page_end=page_no,
                        level=1,
                        heading_path=current_path,
                    )
                )
                index += 1
                continue
            if _PLAIN_SECTION_RE.match(stripped):
                flush_paragraph()
                current_path = _heading_path(heading_stack, 2, stripped)
                blocks.append(
                    Block(
                        type=BLOCK_HEADING,
                        text=stripped,
                        page_start=page_no,
                        page_end=page_no,
                        level=2,
                        heading_path=current_path,
                    )
                )
                index += 1
                continue

        if _RULE_RE.match(line):
            flush_paragraph()
            blocks.append(
                Block(
                    type=BLOCK_RULE,
                    text="",
                    page_start=page_no,
                    page_end=page_no,
                    heading_path=current_path,
                )
            )
            index += 1
            continue

        if _LIST_RE.match(line):
            collected, next_index = _collect(
                entries,
                index,
                lambda value: bool(_LIST_RE.match(value))
                or (bool(value.strip()) and value[:1] in (" ", "\t")),
            )
            index = next_index
            flush_paragraph()
            start, end = _page_span(collected)
            blocks.append(
                Block(
                    type=BLOCK_LIST,
                    text=_join(collected),
                    page_start=start,
                    page_end=end,
                    heading_path=current_path,
                )
            )
            continue

        if stripped.startswith(">"):
            collected, next_index = _collect(
                entries, index, lambda value: value.strip().startswith(">")
            )
            index = next_index
            flush_paragraph()
            text = "\n".join(
                item.lstrip().lstrip(">").strip() for item, _ in collected
            ).strip()
            if text:
                start, end = _page_span(collected)
                blocks.append(
                    Block(
                        type=BLOCK_QUOTE,
                        text=text,
                        page_start=start,
                        page_end=end,
                        heading_path=current_path,
                    )
                )
            continue

        paragraph.append((line, page_no))
        index += 1

    flush_paragraph()
    return blocks
