# 模块职责：从 PyMuPDF 页面提取结构保真的 Markdown（矢量表格转管道表并去重正文）。
# 对外函数：
# - extract_page_markdown(page)：检测有效表格并输出标准 Markdown 表格；无表时保持纯文本提取。
from __future__ import annotations

import re
from typing import Any

_MULTI_BLANK_LINE = re.compile(r"\n{3,}")


def _normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    return _MULTI_BLANK_LINE.sub("\n\n", "\n".join(lines)).strip()


def _clean_cell(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("|", "\\|").replace("\n", "<br>")
    return text.strip()


def _rows_to_markdown(raw_rows: list[list[Any]]) -> str | None:
    if len(raw_rows) < 2:
        return None
    width = max((len(row) for row in raw_rows), default=0)
    if width < 2:
        return None

    rows = [
        [_clean_cell(row[idx] if idx < len(row) else None) for idx in range(width)]
        for row in raw_rows
    ]
    # 剔除所有行均为空的幽灵列（PyMuPDF 在粗边框/双线表格下偶尔多检出空列）。
    active_cols = [
        col for col in range(width) if any(row[col] for row in rows)
    ]
    if len(active_cols) < 2:
        return None
    rows = [[row[col] for col in active_cols] for row in rows]
    width = len(active_cols)

    non_empty = sum(1 for row in rows for cell in row if cell)
    if non_empty < 2:
        return None

    header = rows[0]
    if not any(cell for cell in header):
        header = [f"列{index + 1}" for index in range(width)]

    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join("---" for _ in range(width)) + " |",
    ]
    for row in rows[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _overlaps_table(
    text_bbox: tuple[float, float, float, float],
    table_bboxes: list[tuple[float, float, float, float]],
) -> bool:
    tx0, ty0, tx1, ty1 = text_bbox
    text_area = (tx1 - tx0) * (ty1 - ty0)
    if text_area <= 0:
        cx = (tx0 + tx1) / 2.0
        cy = (ty0 + ty1) / 2.0
        return any(
            (bx0 - 2) <= cx <= (bx1 + 2) and (by0 - 2) <= cy <= (by1 + 2)
            for bx0, by0, bx1, by1 in table_bboxes
        )

    for bx0, by0, bx1, by1 in table_bboxes:
        ix0 = max(tx0, bx0)
        iy0 = max(ty0, by0)
        ix1 = min(tx1, bx1)
        iy1 = min(ty1, by1)
        if ix1 > ix0 and iy1 > iy0:
            inter_area = (ix1 - ix0) * (iy1 - iy0)
            if inter_area / text_area >= 0.5:
                return True
    return False


def extract_page_markdown(page: Any) -> str:
    """提取单页内容；有矢量表格时转为 Markdown 表格并与周边段落按阅读顺序合并。"""
    tables: list[tuple[tuple[float, float, float, float], str]] = []
    try:
        finder = page.find_tables()
        for table in getattr(finder, "tables", ()) or ():
            bbox = getattr(table, "bbox", None)
            if bbox is None or len(bbox) != 4:
                continue
            md = _rows_to_markdown(table.extract() or [])
            if md:
                tables.append(
                    ((float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])), md)
                )
    except Exception:  # noqa: BLE001 - 表格探测器异常时退回纯文本，不阻断整页读取
        tables = []

    if not tables:
        return _normalize_text(page.get_text("text") or "")

    table_bboxes = [bbox for bbox, _ in tables]
    elements: list[tuple[float, float, str]] = [
        (round(bbox[1], 1), round(bbox[0], 1), md) for bbox, md in tables
    ]

    for block in page.get_text("blocks") or ():
        if len(block) < 7 or int(block[6]) != 0:
            continue
        tbbox = (float(block[0]), float(block[1]), float(block[2]), float(block[3]))
        if _overlaps_table(tbbox, table_bboxes):
            continue
        cleaned = _normalize_text(str(block[4] or ""))
        if cleaned:
            elements.append((round(tbbox[1], 1), round(tbbox[0], 1), cleaned))

    if not elements:
        return _normalize_text(page.get_text("text") or "")

    elements.sort(key=lambda item: (item[0], item[1]))
    return _MULTI_BLANK_LINE.sub(
        "\n\n", "\n\n".join(part for _, _, part in elements)
    ).strip()
