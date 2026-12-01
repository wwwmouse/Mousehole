"""Word / Excel → Markdown 接入测试。

覆盖：标题/列表/表格结构、合并单元格、截断警告、旧版格式显式拒绝、
上传后 /content 返回 Markdown。
"""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient

from app.modules.document import service as document_service
from app.modules.document.parsers_office import docx_to_markdown, xlsx_to_markdown
from app.shared.exceptions import FileParseError


def _docx_bytes() -> bytes:
    from docx import Document

    document = Document()
    document.add_heading("学生手册", level=1)
    document.add_heading("第一章 总则", level=2)
    document.add_paragraph("第一条 本手册适用于全体学生。")
    document.add_paragraph("要点一", style="List Bullet")
    table = document.add_table(rows=2, cols=3)
    table.cell(0, 0).text = "课程"
    table.cell(0, 1).text = "学分"
    table.cell(0, 2).text = "备注"
    table.cell(1, 0).text = "高等数学"
    table.cell(1, 1).text = "4"
    table.cell(1, 2).text = "必修|基础"
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _xlsx_bytes() -> bytes:
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "成绩"
    sheet["A1"] = "课程"
    sheet["B1"] = "学分"
    sheet["A2"] = "高等数学"
    sheet["B2"] = 4
    sheet.merge_cells("A3:A4")
    sheet["A3"] = "合计"
    second = workbook.create_sheet("说明")
    second["A1"] = "备注"
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_docx_preserves_headings_lists_and_tables() -> None:
    result = docx_to_markdown(_docx_bytes())

    assert "# 学生手册" in result.text
    assert "## 第一章 总则" in result.text
    assert "第一条 本手册适用于全体学生。" in result.text
    assert "- 要点一" in result.text
    assert "| 课程 | 学分 | 备注 |" in result.text
    assert "高等数学" in result.text
    # 单元格内的竖线必须转义，否则 Markdown 表格会错列。
    assert "必修\\|基础" in result.text
    assert result.section_count == 2
    assert result.table_count == 1


def test_xlsx_preserves_sheets_merged_cells_and_values() -> None:
    result = xlsx_to_markdown(_xlsx_bytes())

    assert "## Sheet: 成绩" in result.text
    assert "## Sheet: 说明" in result.text
    assert "| 课程 | 学分 |" in result.text
    assert "| 高等数学 | 4 |" in result.text
    # 合并单元格在合并范围内重复左上角的值，避免空列。
    assert result.text.count("合计") == 2
    assert result.sheet_count == 2
    assert result.table_count == 2
    assert result.warnings == []


def test_xlsx_reports_truncation_explicitly() -> None:
    result = xlsx_to_markdown(_xlsx_bytes(), max_rows=1, max_cols=1)

    assert result.warnings, "截断必须产生 warning"
    assert "已截断" in result.text
    assert "## Sheet: 成绩" in result.text


def test_empty_office_document_fails_explicitly() -> None:
    from openpyxl import Workbook

    empty = Workbook()
    buffer = io.BytesIO()
    empty.save(buffer)

    with pytest.raises(FileParseError):
        xlsx_to_markdown(buffer.getvalue())


def test_extract_text_dispatches_office_and_rejects_legacy_formats() -> None:
    markdown = document_service.extract_text("docx", _docx_bytes())
    assert markdown.startswith("# 学生手册")

    with pytest.raises(FileParseError):
        document_service.extract_text("doc", b"legacy binary")
    with pytest.raises(FileParseError):
        document_service.extract_text("xls", b"legacy binary")


def test_upload_docx_and_read_markdown_content(client: TestClient) -> None:
    uploaded = client.post(
        "/api/v1/files",
        files={
            "file": (
                "学生手册.docx",
                _docx_bytes(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    body = uploaded.json()
    assert body["file_type"] == "docx"

    content = client.get(f"/api/v1/files/{body['id']}/content")
    assert content.status_code == 200, content.text
    assert "## 第一章 总则" in content.json()["text"]


def test_legacy_doc_upload_is_rejected_with_guidance(client: TestClient) -> None:
    uploaded = client.post(
        "/api/v1/files",
        files={"file": ("旧版.doc", b"legacy", "application/msword")},
    )
    assert uploaded.status_code == 415
    message = uploaded.json()["error"]["message"]
    assert "另存为 .docx" in message
