"""v0.9.2: Artifact citations snapshot, from-message conversion, and DOCX export."""

from __future__ import annotations

import io
import uuid

from docx import Document
from fastapi.testclient import TestClient

from app.modules.artifact import docx_exporter, service as artifact_service
from app.modules.conversation import service as conversation_service
from app.modules.conversation import tools as chat_tools
from app.modules.conversation.chat_context import ChatFileContext
from app.modules.task.models import Task


def test_docx_exporter_renders_headings_list_table_code_and_citations() -> None:
    md = (
        "# 一级标题\n\n"
        "普通段落包含 **加粗**、*斜体* 和 `code` [S1]。\n\n"
        "- 项目 A\n"
        "- 项目 B\n\n"
        "| 列一 | 列二 |\n"
        "| --- | --- |\n"
        "| 值1 | 值2 |\n\n"
        "```python\n"
        "print('hello')\n"
        "```\n"
    )
    citations = [
        {
            "source_id": "S1",
            "filename": "handbook.pdf",
            "page_no": 12,
            "quote": "这是一段原文依据。",
        }
    ]
    data = docx_exporter.render_artifact_docx("测试报告", md, citations=citations)
    assert data[:2] == b"PK"

    doc = Document(io.BytesIO(data))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "测试报告" in full_text
    assert "一级标题" in full_text
    assert "项目 A" in full_text
    assert "print('hello')" in full_text
    assert "参考来源" in full_text
    assert "[S1] handbook.pdf p.12" in full_text
    assert len(doc.tables) == 1
    assert doc.tables[0].cell(0, 0).text == "列一"
    assert doc.tables[0].cell(1, 1).text == "值2"


def test_save_artifact_tool_persists_citations(db_session, workspace) -> None:
    task = Task(workspace_id=workspace.id, title="引用成果测试")
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)

    ctx = ChatFileContext(
        text="[S1] guide.pdf 第 5 页\n规定内容",
        files=[],
        citations=[
            {
                "source_id": "S1",
                "file_id": str(uuid.uuid4()),
                "filename": "guide.pdf",
                "page_no": 5,
                "quote": "规定内容",
            }
        ],
        kind="rag",
    )
    result = chat_tools._save_artifact(
        db_session,
        task,
        {"title": "总结", "content": "根据资料 [S1]，结论如下。"},
        file_context=ctx,
    )
    assert result["ok"] is True
    assert result["citation_count"] == 1

    saved = artifact_service.get_artifact(db_session, uuid.UUID(result["artifact_id"]))
    assert saved.source_type == "chat"
    assert saved.citations is not None
    assert saved.citations[0]["source_id"] == "S1"
    assert saved.citations[0]["filename"] == "guide.pdf"


def test_from_message_and_export_docx_endpoint(
    client: TestClient, db_session
) -> None:
    task_resp = client.post("/api/v1/tasks", json={"title": "转存导出任务"})
    assert task_resp.status_code == 201
    task_id = uuid.UUID(task_resp.json()["id"])
    task = db_session.get(Task, task_id)
    assert task is not None

    conv = conversation_service.get_or_create_conversation(db_session, task)
    msg = conversation_service.append_message(
        db_session,
        conv,
        role="assistant",
        content="# 结论摘要\n\n核心结论 [S1]。",
        metadata={
            "citations": [
                {
                    "source_id": "S1",
                    "filename": "policy.pdf",
                    "page_no": 3,
                    "quote": "核心条款原文",
                }
            ]
        },
    )
    db_session.commit()

    created = client.post(
        f"/api/v1/tasks/{task_id}/artifacts/from-message",
        json={"message_id": str(msg.id)},
    )
    assert created.status_code == 201, created.text
    artifact = created.json()
    assert artifact["source_message_id"] == str(msg.id)
    assert artifact["source_type"] == "chat"
    assert artifact["citations"][0]["source_id"] == "S1"

    exported = client.get(f"/api/v1/artifacts/{artifact['id']}/export?format=docx")
    assert exported.status_code == 200
    assert (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        in exported.headers["content-type"]
    )
    doc = Document(io.BytesIO(exported.content))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "结论摘要" in text
    assert "policy.pdf p.3" in text

    # Editing creates a new version that inherits citations automatically.
    v2 = client.post(
        f"/api/v1/artifact-series/{artifact['series_id']}/versions",
        json={"content": "# 修订版\n\n依然引用 [S1]。", "source_type": "manual"},
    )
    assert v2.status_code == 201
    assert v2.json()["version"] == 2
    assert v2.json()["citations"][0]["source_id"] == "S1"


def test_docx_exporter_renders_task_lists_and_display_math() -> None:
    md = (
        "# 公式与待办\n\n"
        "- [x] 完成校验\n"
        "- [ ] 人工复核\n\n"
        "$$E = mc^2$$\n\n"
        "$$\n"
        "\\sum_{i=1}^{n} x_i = S\n"
        "$$\n"
    )
    data = docx_exporter.render_artifact_docx("公式与待办", md)
    assert data[:2] == b"PK"
    doc = Document(io.BytesIO(data))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "☑ 完成校验" in full_text
    assert "☐ 人工复核" in full_text
    assert "E = mc^2" in full_text
    assert "\\sum_{i=1}^{n} x_i = S" in full_text

