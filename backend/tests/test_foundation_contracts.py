"""地基收口的契约测试（v0.4.x 收口）。

这些测试锁定四个容易被后续开发破坏的约定：
1. 降级必须可见：工具 pre-pass 失败时 done 事件要带 degraded；
2. RAG 失败回退全文时，上下文要带降级原因，不能只写日志；
3. Execution 创建只有一条路径：Skill/模型/参数默认值由 Service 统一解析；
4. 内置 Skill 定义只有一个事实源（registry.SKILLS）。
"""

from __future__ import annotations

import json
import uuid

from fastapi.testclient import TestClient

from app.modules.conversation.chat_context import build_file_context
from app.modules.execution import service as execution_service
from app.modules.file.models import File, ProjectFile
from app.modules.model import service as model_service
from app.modules.project.models import Project
from app.modules.skill import registry as skill_registry
from app.modules.skill import service as skill_service
from app.modules.task.models import Task


def _resolve_model(*args, **kwargs):
    return "deepseek", "deepseek-flash", {}


async def _stream(
    provider, model, messages, *, tools=None, temperature=None, max_tokens=None, thinking=None
):
    yield {"type": "delta", "text": "回答"}
    yield {"type": "delta", "text": "完成"}


def _done_payload(body: str) -> dict:
    line = next(
        line
        for line in body.splitlines()
        if line.startswith("data: ") and '"message_id"' in line
    )
    return json.loads(line.split("data: ", 1)[1])


def test_chat_tool_prepass_failure_is_reported_in_done(
    client: TestClient, monkeypatch
) -> None:
    """首轮带工具流式调用失败 → 降级为普通对话，但 done 与消息元数据必须显式记录。"""
    async def _stream_fail_on_tools(
        provider, model, messages, *, tools=None, temperature=None, max_tokens=None, thinking=None
    ):
        if tools:
            raise RuntimeError("provider does not support tools")
        yield {"type": "delta", "text": "回答"}
        yield {"type": "delta", "text": "完成"}

    monkeypatch.setattr(model_service, "resolve_model", _resolve_model)
    monkeypatch.setattr(model_service, "stream_chat", _stream_fail_on_tools)
    task_id = client.post("/api/v1/tasks", json={"title": "降级测试"}).json()["id"]

    with client.stream(
        "POST", f"/api/v1/tasks/{task_id}/messages", json={"content": "你好"}
    ) as response:
        body = "".join(response.iter_text())

    payload = _done_payload(body)
    assert payload["tools_enabled"] is False
    assert payload["degraded"][0]["kind"] == "tools"
    assert "降级" in payload["degraded"][0]["reason"]

    assistant_meta = client.get(f"/api/v1/tasks/{task_id}/messages").json()[
        "messages"
    ][-1]["metadata"]
    assert assistant_meta["degraded"][0]["kind"] == "tools"
    # 该 Task 没有可用文件：上下文路径为空，不能伪装成 full_text。
    assert assistant_meta["context"] == {
        "kind": None,
        "degraded_reason": None,
    }


def test_rag_failure_falls_back_with_visible_reason(
    monkeypatch, db_session, workspace
) -> None:
    """RAG 抛错时仍返回全文上下文，但必须带上可核对的降级原因。"""
    now = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    file = File(
        filename="guide.md",
        storage_key=f"objects/test/{uuid.uuid4().hex}.md",
        file_type="md",
        mime_type="text/markdown",
        size=10,
        content_hash=uuid.uuid4().hex * 2,
        created_at=now,
        updated_at=now,
    )
    project = Project(workspace_id=workspace.id, name="RAG 降级")
    db_session.add_all([file, project])
    db_session.flush()
    db_session.add(ProjectFile(project_id=project.id, file_id=file.id))
    task = Task(
        workspace_id=workspace.id, project_id=project.id, title="RAG 降级 task"
    )
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)

    def _boom(*args, **kwargs):
        raise RuntimeError("embedding 服务不可用")

    from app.modules.rag import service as rag_service

    monkeypatch.setattr(rag_service, "should_use_rag", _boom)
    monkeypatch.setattr(
        "app.modules.conversation.chat_context._read_excerpt",
        lambda storage, file_row: "全文正文",
    )

    context = build_file_context(db_session, task, query="资料里写了什么？")

    assert context is not None
    assert context.kind == "full_text"
    assert context.degraded_reason is not None
    assert "RAG 检索失败" in context.degraded_reason
    assert "全文正文" in context.text


def test_start_execution_applies_workspace_defaults_and_resolves_skill(
    monkeypatch, db_session, workspace
) -> None:
    """Execution 创建只有一条路径：默认值回退与 Skill 解析都在 Service 内。"""
    monkeypatch.setattr(model_service, "resolve_model", _resolve_model)
    workspace.default_temperature = 0.2
    workspace.default_max_tokens = 1234
    db_session.commit()
    task = Task(workspace_id=workspace.id, title="执行地基")
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)

    execution = execution_service.start_execution(
        db_session, task, skill_id="content_summary"
    )

    assert execution.status == "pending"
    assert execution.sequence == 1
    assert execution.temperature == 0.2
    assert execution.max_tokens == 1234
    assert execution.model_provider == "deepseek"
    assert execution.skill_name == "内容摘要"
    assert execution.input_summary == "执行地基 · 内容摘要"


def test_builtin_skill_definitions_are_single_source() -> None:
    """registry.SKILLS 是唯一事实源；种子元组必须由它派生。"""
    assert set(skill_service.BUILTIN_IDS) == set(skill_registry.SKILLS)
    for code, definition in skill_registry.SKILLS.items():
        name, description, instruction, system_prompt = (
            skill_service.BUILTIN_DEFINITIONS[code]
        )
        assert name == definition.name
        assert description == definition.description
        assert instruction == definition.instruction
        assert system_prompt == definition.system_prompt
        assert instruction.strip(), "内置 Skill 必须有输出要求"
