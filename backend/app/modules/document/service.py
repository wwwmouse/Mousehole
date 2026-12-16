# 模块职责：按文件类型分发文本解析，统一抛 FileParseError。
# 对外函数：
# - normalize_file_type(file_type)：规范化扩展名（小写、去点）。
# - extract_text(file_type, data)：读取支持格式的文本；PDF 走 parsers.parse_pdf。
"""Document processing service: dispatch raw file bytes to the right parser."""

from __future__ import annotations

from app.modules.document.parsers import (
    parse_csv_to_markdown,
    parse_markdown,
    parse_pdf,
    parse_text,
)
from app.shared.exceptions import FileParseError

SUPPORTED_FILE_TYPES = (
    "pdf",
    "docx",
    "xlsx",
    "md",
    "markdown",
    "txt",
    "json",
    "yaml",
    "csv",
    "html",
    "css",
)


def _parse_docx(data: bytes) -> str:
    """Word → Markdown 正文；依赖延迟导入，避免拖慢应用启动。"""
    from app.modules.document.parsers_office import docx_to_markdown

    return docx_to_markdown(data).text


def _parse_xlsx(data: bytes) -> str:
    """Excel → Markdown 表格；依赖延迟导入，避免拖慢应用启动。"""
    from app.modules.document.parsers_office import xlsx_to_markdown

    return xlsx_to_markdown(data).text

_PARSERS = {
    "pdf": parse_pdf,
    "docx": _parse_docx,
    "xlsx": _parse_xlsx,
    "md": parse_markdown,
    "markdown": parse_markdown,
    "txt": parse_text,
    # Structured / design reference formats are read as plain text. They are
    # never executed or rendered by the backend.
    "json": parse_text,
    "yaml": parse_text,
    "csv": parse_csv_to_markdown,
    "html": parse_text,
    "css": parse_text,
}


def normalize_file_type(file_type: str | None) -> str:
    """Return the canonical lowercase extension without a leading dot."""
    return (file_type or "").strip().lower().lstrip(".")


def extract_text(file_type: str | None, data: bytes) -> str:
    """Extract text for a supported file type.

    Unknown types and empty extraction raise FileParseError instead of
    silently returning an empty string.
    """
    parser = _PARSERS.get(normalize_file_type(file_type))
    if parser is None:
        raise FileParseError(
            f"不支持的文件类型：{file_type or '未知'}",
            details={"file_type": file_type, "supported": list(SUPPORTED_FILE_TYPES)},
        )
    try:
        text = parser(data)
    except FileParseError:
        raise
    except Exception as exc:
        raise FileParseError(f"文件解析失败：{exc}") from exc
    if not text or not text.strip():
        raise FileParseError("文件中未提取到文本")
    return text
