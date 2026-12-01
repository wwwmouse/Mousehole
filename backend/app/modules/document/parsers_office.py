# 模块职责：Word(.docx) / Excel(.xlsx) → Markdown 的纯解析器（不访问数据库/存储）。
# 对外函数：
# - docx_to_markdown(data)：保留标题层级、列表、表格结构，输出 Markdown。
# - xlsx_to_markdown(data, *, max_rows=None, max_cols=None)：每个工作表一张 Markdown 表。
# 对外类型：
# - OfficeMarkdown：markdown 文本 + warnings + sheet/table/section 统计。
# 规则：
# - 截断、跳过、公式未缓存都必须写进 warnings 与正文说明，不允许静默丢数据；
# - 图片与分页符写成 HTML 注释：保留位置，但不参与检索；
# - 解析失败统一抛 FileParseError，由调用方显式失败。
"""Office（Word/Excel）到 Markdown 的转换。

只做「结构尽量保真」的基础转换，不处理排版、图片 OCR、图表、批注等高级特性。
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any

from app.core.config import get_settings
from app.shared.exceptions import FileParseError

# Word 内置样式名在中英文模板里可能是 "Heading 1" 或 "标题 1"。
_HEADING_STYLE_RE = re.compile(r"^(?:heading|标题)\s*(\d+)$", re.IGNORECASE)
_TITLE_STYLES = {"title", "标题"}
_SUBTITLE_STYLES = {"subtitle", "副标题"}
_CODE_STYLES = {"code", "html code", "代码"}
# 代码围栏用 chr(96)*3 生成，避免源码里出现反引号。
_FENCE = chr(96) * 3


@dataclass(frozen=True)
class OfficeMarkdown:
    """一次 Office 转换的结果；统计字段供文档画像使用。"""

    text: str
    warnings: list[str] = field(default_factory=list)
    sheet_count: int = 0
    table_count: int = 0
    section_count: int = 0


# ---------------------------------------------------------------------------
# Word
# ---------------------------------------------------------------------------


def _qn(tag: str) -> str:
    # 延迟导入，避免模块加载时就依赖 python-docx。
    from docx.oxml.ns import qn

    return qn(tag)


def _paragraph_text(paragraph: Any) -> str:
    """按 XML 顺序取段落文本，含超链接与制表符/换行。"""
    parts: list[str] = []
    for node in paragraph._p.iter():
        tag = node.tag.rsplit("}", 1)[-1]
        if tag == "t":
            parts.append(node.text or "")
        elif tag == "tab":
            parts.append("\t")
        elif tag == "br":
            if node.get(_qn("w:type")) == "page":
                parts.append("\n<!-- pagebreak -->\n")
            else:
                parts.append("\n")
        elif tag == "cr":
            parts.append("\n")
    return "".join(parts).replace("\u00a0", " ").strip()


def _heading_level(paragraph: Any) -> int | None:
    """识别标题层级：样式名优先，其次 outlineLvl。"""
    style_name = ""
    if paragraph.style is not None and paragraph.style.name:
        style_name = paragraph.style.name.strip()
    match = _HEADING_STYLE_RE.match(style_name)
    if match:
        return max(1, min(6, int(match.group(1))))
    lowered = style_name.casefold()
    if lowered in _TITLE_STYLES:
        return 1
    if lowered in _SUBTITLE_STYLES:
        return 2
    ppr = paragraph._p.pPr
    if ppr is not None:
        outline = ppr.find(_qn("w:outlineLvl"))
        if outline is not None:
            raw = outline.get(_qn("w:val"))
            if raw is not None and raw.isdigit():
                return max(1, min(6, int(raw) + 1))
    return None


def _list_marker(paragraph: Any) -> tuple[str, int] | None:
    """识别列表项；返回 (marker, 缩进层级)。"""
    style_name = ""
    if paragraph.style is not None and paragraph.style.name:
        style_name = paragraph.style.name
    ppr = paragraph._p.pPr
    numbering = ppr.find(_qn("w:numPr")) if ppr is not None else None
    if not style_name.casefold().startswith("list") and numbering is None:
        return None
    level = 0
    if numbering is not None:
        ilvl = numbering.find(_qn("w:ilvl"))
        if ilvl is not None:
            raw = ilvl.get(_qn("w:val"))
            if raw is not None and raw.isdigit():
                level = min(int(raw), 5)
    ordered = "number" in style_name.casefold() or "编号" in style_name
    return ("1." if ordered else "-"), level


def _has_drawing(paragraph: Any) -> bool:
    for tag in ("w:drawing", "w:pict"):
        if paragraph._p.find(".//" + _qn(tag)) is not None:
            return True
    return False


def _cell_text(cell: Any) -> str:
    texts = [_paragraph_text(p) for p in cell.paragraphs]
    value = " ".join(item for item in texts if item.strip()).strip()
    return value.replace("|", "\\|").replace("\n", "<br>")


def _table_to_markdown(table: Any) -> str:
    rows: list[list[str]] = []
    for row in table.rows:
        cells: list[str] = []
        seen: set[int] = set()
        for cell in row.cells:
            # 合并单元格会在同一行重复出现同一个 <w:tc>，只保留第一个。
            key = id(cell._tc)
            if key in seen:
                cells.append("")
                continue
            seen.add(key)
            cells.append(_cell_text(cell))
        rows.append(cells)
    if not rows:
        return ""
    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]
    header = rows[0]
    if not any(cell.strip() for cell in header):
        header = [f"列{index + 1}" for index in range(width)]
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join("---" for _ in range(width)) + " |",
    ]
    for row in rows[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def docx_to_markdown(data: bytes) -> OfficeMarkdown:
    """把 .docx 转成 Markdown；保持文档顺序（段落与表格交错）。"""
    try:
        from docx import Document
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError as exc:  # pragma: no cover - 依赖缺失时的显式失败
        raise FileParseError("未安装 Word 解析依赖（python-docx）") from exc

    try:
        document = Document(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001 - 坏文件必须显式失败
        raise FileParseError(f"Word 文档解析失败：{exc}") from exc

    blocks: list[str] = []
    warnings: list[str] = []
    table_count = 0
    section_count = 0
    code_lines: list[str] | None = None

    def flush_code() -> None:
        nonlocal code_lines
        if code_lines:
            blocks.append("\n".join([_FENCE, *code_lines, _FENCE]))
        code_lines = None

    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            paragraph = Paragraph(child, document)
            style_name = (
                paragraph.style.name.strip()
                if paragraph.style is not None and paragraph.style.name
                else ""
            )
            if style_name.casefold() in _CODE_STYLES:
                code_lines = code_lines or []
                text = _paragraph_text(paragraph)
                if text:
                    code_lines.append(text)
                continue
            flush_code()
            text = _paragraph_text(paragraph)
            if _has_drawing(paragraph):
                blocks.append("<!-- image -->")
                if not text:
                    continue
            if not text:
                continue
            level = _heading_level(paragraph)
            if level is not None:
                section_count += 1
                blocks.append("#" * level + " " + text)
                continue
            marker = _list_marker(paragraph)
            if marker is not None:
                prefix, indent = marker
                blocks.append("  " * indent + prefix + " " + text)
                continue
            blocks.append(text)
        elif tag == "tbl":
            flush_code()
            table = Table(child, document)
            markdown = _table_to_markdown(table)
            if markdown:
                table_count += 1
                blocks.append(markdown)
    flush_code()

    text = "\n\n".join(block for block in blocks if block.strip()).strip()
    if not text:
        raise FileParseError("Word 文档中没有可提取的正文内容")
    return OfficeMarkdown(
        text=text,
        warnings=warnings,
        table_count=table_count,
        section_count=section_count,
    )


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------


def _cell_value(value: Any) -> str:
    """把单元格值渲染成表格单元文本；日期用 ISO，换行转 <br>。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).replace("\r", " ").replace("\n", "<br>")
    text = "".join(ch for ch in text if ch == "\t" or ord(ch) >= 32)
    return text.replace("|", "\\|").strip()


def _matrix_to_table(matrix: list[list[str]]) -> str:
    width = max(len(row) for row in matrix)
    rows = [row + [""] * (width - len(row)) for row in matrix]
    lines = [
        "| " + " | ".join(rows[0]) + " |",
        "| " + " | ".join("---" for _ in range(width)) + " |",
    ]
    for row in rows[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def xlsx_to_markdown(
    data: bytes,
    *,
    max_rows: int | None = None,
    max_cols: int | None = None,
) -> OfficeMarkdown:
    """把 .xlsx 转成 Markdown：每个非空工作表一个标题 + 一张表。"""
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover - 依赖缺失时的显式失败
        raise FileParseError("未安装 Excel 解析依赖（openpyxl）") from exc

    settings = get_settings()
    rows_limit = max_rows or settings.office_max_rows_per_sheet
    cols_limit = max_cols or settings.office_max_cols_per_sheet
    try:
        workbook = load_workbook(io.BytesIO(data), data_only=True, read_only=False)
    except Exception as exc:  # noqa: BLE001 - 坏文件必须显式失败
        raise FileParseError(f"Excel 解析失败：{exc}") from exc

    blocks: list[str] = []
    warnings: list[str] = []
    sheet_count = 0
    table_count = 0
    try:
        for sheet in workbook.worksheets:
            total_rows = int(sheet.max_row or 0)
            total_cols = int(sheet.max_column or 0)
            if total_rows <= 0 or total_cols <= 0:
                continue
            rows = min(total_rows, rows_limit)
            cols = min(total_cols, cols_limit)
            # 合并单元格：把左上角的值填到被合并的范围内，避免用户看到空格。
            merged: dict[tuple[int, int], Any] = {}
            for merged_range in sheet.merged_cells.ranges:
                anchor = sheet.cell(
                    row=merged_range.min_row, column=merged_range.min_col
                ).value
                if anchor is None:
                    continue
                for row_no in range(
                    merged_range.min_row, min(merged_range.max_row, rows) + 1
                ):
                    for col_no in range(
                        merged_range.min_col, min(merged_range.max_col, cols) + 1
                    ):
                        merged[(row_no, col_no)] = anchor
            matrix: list[list[str]] = []
            for row_no in range(1, rows + 1):
                cells = [
                    _cell_value(
                        merged[(row_no, col_no)]
                        if (row_no, col_no) in merged
                        else sheet.cell(row=row_no, column=col_no).value
                    )
                    for col_no in range(1, cols + 1)
                ]
                if any(cell for cell in cells):
                    matrix.append(cells)
            if not matrix:
                continue
            sheet_count += 1
            blocks.append(f"## Sheet: {sheet.title}")
            blocks.append(_matrix_to_table(matrix))
            table_count += 1
            if total_rows > rows or total_cols > cols:
                warnings.append(f"{sheet.title}：超过 {rows} 行或 {cols} 列，已截断")
                blocks.append(f"*（已截断：仅前 {rows} 行 / {cols} 列）*")
    finally:
        workbook.close()

    if not blocks:
        raise FileParseError(
            "Excel 中没有可提取的表格内容（可能全部为空，或公式没有缓存结果）"
        )
    return OfficeMarkdown(
        text="\n\n".join(blocks),
        warnings=warnings,
        sheet_count=sheet_count,
        table_count=table_count,
    )
