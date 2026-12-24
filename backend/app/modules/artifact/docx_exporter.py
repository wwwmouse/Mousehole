# 模块职责：基于已安装的 python-docx 将 Artifact Markdown 导出为 DOCX（零新依赖）。
# 对外函数：
# - render_artifact_docx(title, markdown, citations=None) -> bytes
from __future__ import annotations

import io
import re
from typing import Any

from docx import Document
from docx.shared import Pt, RGBColor

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_TASK_RE = re.compile(r"^\s*[-*+]\s+\[([ xX])\]\s+(.*)$")
_UL_RE = re.compile(r"^\s*[-*+]\s+(.*)$")
_OL_RE = re.compile(r"^\s*\d+[.)]\s+(.*)$")
_QUOTE_RE = re.compile(r"^\s*>\s?(.*)$")
_RULE_RE = re.compile(r"^\s*([-*_])(?:\s*\1){2,}\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?[\s:|-]+\|[\s:|-]*$")
_INLINE_RE = re.compile(
    r"(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\*[^*\n]+\*|_[^_\n]+_)"
)


def _add_inline_runs(paragraph: Any, text: str) -> None:
    """Append runs supporting bold, italic, and inline code."""
    pos = 0
    for match in _INLINE_RE.finditer(text):
        if match.start() > pos:
            paragraph.add_run(text[pos : match.start()])
        token = match.group(0)
        if token.startswith("`") and token.endswith("`"):
            run = paragraph.add_run(token[1:-1])
            run.font.name = "Consolas"
            run.font.size = Pt(9.5)
            run.font.color.rgb = RGBColor(0x33, 0x41, 0x55)
        elif (token.startswith("**") and token.endswith("**")) or (
            token.startswith("__") and token.endswith("__")
        ):
            run = paragraph.add_run(token[2:-2])
            run.bold = True
        else:
            run = paragraph.add_run(token[1:-1])
            run.italic = True
        pos = match.end()
    if pos < len(text):
        paragraph.add_run(text[pos:])


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _add_table(doc: Any, rows: list[list[str]]) -> None:
    if not rows:
        return
    col_count = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=col_count)
    table.style = "Table Grid"
    for r_idx, row_cells in enumerate(rows):
        row = table.rows[r_idx]
        for c_idx in range(col_count):
            cell_text = row_cells[c_idx] if c_idx < len(row_cells) else ""
            p = row.cells[c_idx].paragraphs[0]
            if r_idx == 0:
                run = p.add_run(cell_text)
                run.bold = True
            else:
                _add_inline_runs(p, cell_text)


def _add_code_block(doc: Any, code_lines: list[str]) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Pt(12)
    run = p.add_run("\n".join(code_lines))
    run.font.name = "Consolas"
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)


def _add_math_block(doc: Any, math_lines: list[str]) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Pt(18)
    run = p.add_run("\n".join(math_lines).strip())
    run.font.name = "Cambria Math"
    run.font.size = Pt(10.5)
    run.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)


def _format_citation_line(item: dict[str, Any]) -> str:
    source_id = str(item.get("source_id") or "").strip() or "S?"
    filename = str(item.get("filename") or "未知文件").strip()
    page_no = item.get("page_no")
    page_text = f" p.{page_no}" if page_no is not None else ""
    snippet = str(item.get("quote") or item.get("snippet") or "").strip()
    if snippet:
        snippet = snippet.replace("\n", " ")[:120]
        return f"[{source_id}] {filename}{page_text} — {snippet}"
    return f"[{source_id}] {filename}{page_text}"


def render_artifact_docx(
    title: str,
    markdown: str,
    citations: list[dict[str, Any]] | None = None,
) -> bytes:
    """Render an Artifact's Markdown and optional citations into DOCX bytes."""
    doc = Document()
    clean_title = (title or "").strip()
    if clean_title:
        doc.add_heading(clean_title, level=0)

    lines = (markdown or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        stripped = line.strip()

        if not stripped:
            idx += 1
            continue

        if stripped.startswith("$$"):
            rest = stripped[2:]
            if rest.endswith("$$") and len(rest) >= 2:
                formula = rest[:-2].strip()
                if formula:
                    _add_math_block(doc, [formula])
                idx += 1
                continue
            math_lines = [rest] if rest.strip() else []
            idx += 1
            while idx < len(lines):
                cur_s = lines[idx].strip()
                if cur_s == "$$":
                    idx += 1
                    break
                if cur_s.endswith("$$"):
                    before = cur_s[:-2].strip()
                    if before:
                        math_lines.append(before)
                    idx += 1
                    break
                math_lines.append(lines[idx])
                idx += 1
            if any(item.strip() for item in math_lines):
                _add_math_block(doc, math_lines)
            continue

        if stripped.startswith("```") or stripped.startswith("~~~"):
            fence = stripped[:3]
            code_lines: list[str] = []
            idx += 1
            while idx < len(lines) and not lines[idx].strip().startswith(fence):
                code_lines.append(lines[idx])
                idx += 1
            if idx < len(lines):
                idx += 1
            _add_code_block(doc, code_lines)
            continue

        if (
            idx + 1 < len(lines)
            and "|" in line
            and _TABLE_SEP_RE.match(lines[idx + 1])
            and "-" in lines[idx + 1]
        ):
            table_rows = [_split_table_row(line)]
            idx += 2
            while idx < len(lines) and "|" in lines[idx] and lines[idx].strip():
                table_rows.append(_split_table_row(lines[idx]))
                idx += 1
            _add_table(doc, table_rows)
            continue

        heading_match = _HEADING_RE.match(line)
        if heading_match:
            level = min(len(heading_match.group(1)), 4)
            doc.add_heading(heading_match.group(2).strip(), level=level)
            idx += 1
            continue

        if _RULE_RE.match(stripped):
            p = doc.add_paragraph("—" * 24)
            for run in p.runs:
                run.font.color.rgb = RGBColor(0x94, 0xA3, 0xB8)
            idx += 1
            continue

        task_match = _TASK_RE.match(line)
        if task_match:
            checked = task_match.group(1).lower() == "x"
            marker = "☑ " if checked else "☐ "
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Pt(18)
            p.add_run(marker)
            _add_inline_runs(p, task_match.group(2))
            idx += 1
            continue

        ul_match = _UL_RE.match(line)
        if ul_match:
            p = doc.add_paragraph(style="List Bullet")
            _add_inline_runs(p, ul_match.group(1))
            idx += 1
            continue

        ol_match = _OL_RE.match(line)
        if ol_match:
            p = doc.add_paragraph(style="List Number")
            _add_inline_runs(p, ol_match.group(1))
            idx += 1
            continue

        quote_match = _QUOTE_RE.match(line)
        if quote_match:
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Pt(18)
            _add_inline_runs(p, quote_match.group(1))
            for run in p.runs:
                run.italic = True
                run.font.color.rgb = RGBColor(0x47, 0x55, 0x69)
            idx += 1
            continue

        para_lines = [stripped]
        idx += 1
        while idx < len(lines):
            nxt = lines[idx]
            nxt_s = nxt.strip()
            if (
                not nxt_s
                or nxt_s.startswith("```")
                or nxt_s.startswith("~~~")
                or nxt_s.startswith("$$")
                or _HEADING_RE.match(nxt)
                or _TASK_RE.match(nxt)
                or _UL_RE.match(nxt)
                or _OL_RE.match(nxt)
                or _QUOTE_RE.match(nxt)
                or _RULE_RE.match(nxt_s)
            ):
                break
            if (
                idx + 1 < len(lines)
                and "|" in nxt
                and _TABLE_SEP_RE.match(lines[idx + 1])
                and "-" in lines[idx + 1]
            ):
                break
            para_lines.append(nxt_s)
            idx += 1
        p = doc.add_paragraph()
        _add_inline_runs(p, " ".join(para_lines))

    if citations:
        doc.add_heading("参考来源", level=2)
        for item in citations:
            if not isinstance(item, dict):
                continue
            doc.add_paragraph(_format_citation_line(item), style="List Number")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
