"""Contract & architecture tests for the v0.9.0 single-loop streaming agent."""

from __future__ import annotations

import ast
import json
import pathlib
import re
from typing import Any

from fastapi.testclient import TestClient

from app.modules.conversation.chat_prompts import TOOL_BUDGET_EXHAUSTED_PROMPT
from app.modules.conversation.chat_turn import MAX_TOOL_ROUNDS
from app.modules.model import service as model_service


def _resolve_stub(*args, **kwargs):
    return "custom", "model-x", {"name": "custom", "base_url": "https://example.invalid/v1"}


def _create_task(client: TestClient, title: str = "single loop test") -> str:
    resp = client.post("/api/v1/tasks", json={"title": title})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def test_work_mode_without_tools_uses_single_stream_call(client: TestClient, monkeypatch) -> None:
    stream_calls = 0
    complete_calls = 0

    async def _fake_complete(*args, **kwargs):
        nonlocal complete_calls
        complete_calls += 1
        raise AssertionError("complete_chat must not be called in normal single-loop flow")

    async def _fake_stream(provider, model, messages, *, tools=None, **kwargs):
        nonlocal stream_calls
        stream_calls += 1
        assert tools, "work mode must pass tool schemas to stream_chat"
        yield {"type": "delta", "text": "直接回答。"}

    monkeypatch.setattr(model_service, "resolve_model", _resolve_stub)
    monkeypatch.setattr(model_service, "complete_chat", _fake_complete)
    monkeypatch.setattr(model_service, "stream_chat", _fake_stream)

    task_id = _create_task(client)
    with client.stream(
        "POST", f"/api/v1/tasks/{task_id}/messages", json={"content": "你好", "mode": "work"}
    ) as resp:
        body = "".join(resp.iter_text())

    assert stream_calls == 1
    assert complete_calls == 0
    assert "event: done" in body
    assert "直接回答。" in body


def test_work_mode_transition_text_and_final_text_joined_with_double_newline(
    client: TestClient, monkeypatch
) -> None:
    stream_calls = 0

    async def _fake_stream(provider, model, messages, *, tools=None, **kwargs):
        nonlocal stream_calls
        stream_calls += 1
        if stream_calls == 1:
            yield {"type": "delta", "text": "我先查看文件。"}
            yield {
                "type": "tool_call_delta",
                "index": 0,
                "id": "call_1",
                "name": "read_task_files",
                "arguments": "{}",
            }
            yield {"type": "finish", "reason": "tool_calls"}
            return
        yield {"type": "delta", "text": "当前没有关联文件。"}

    monkeypatch.setattr(model_service, "resolve_model", _resolve_stub)
    monkeypatch.setattr(model_service, "stream_chat", _fake_stream)

    task_id = _create_task(client)
    with client.stream(
        "POST", f"/api/v1/tasks/{task_id}/messages", json={"content": "查文件", "mode": "work"}
    ) as resp:
        body = "".join(resp.iter_text())

    assert stream_calls == 2
    assert "event: tool_call" in body
    assert "event: tool_result" in body
    messages = client.get(f"/api/v1/tasks/{task_id}/messages").json()["messages"]
    assert messages[-1]["content"] == "我先查看文件。\n\n当前没有关联文件。"


def test_tool_budget_exhausted_triggers_final_no_tools_prompt(
    client: TestClient, monkeypatch
) -> None:
    seen_calls: list[dict[str, Any]] = []

    async def _fake_stream(provider, model, messages, *, tools=None, **kwargs):
        seen_calls.append({"tools": tools, "messages": list(messages)})
        if len(seen_calls) <= MAX_TOOL_ROUNDS:
            yield {
                "type": "tool_call_delta",
                "index": 0,
                "id": f"call_{len(seen_calls)}",
                "name": "read_task_files",
                "arguments": "{}",
            }
            yield {"type": "finish", "reason": "tool_calls"}
            return
        yield {"type": "delta", "text": "预算已耗尽，这是最终总结。"}

    monkeypatch.setattr(model_service, "resolve_model", _resolve_stub)
    monkeypatch.setattr(model_service, "stream_chat", _fake_stream)

    task_id = _create_task(client)
    with client.stream(
        "POST", f"/api/v1/tasks/{task_id}/messages", json={"content": "反复查", "mode": "work"}
    ) as resp:
        body = "".join(resp.iter_text())

    assert len(seen_calls) == MAX_TOOL_ROUNDS + 1
    final_call = seen_calls[-1]
    assert final_call["tools"] is None
    assert any(
        m.get("role") == "system" and TOOL_BUDGET_EXHAUSTED_PROMPT in str(m.get("content", ""))
        for m in final_call["messages"]
    )
    assert "预算已耗尽，这是最终总结。" in body
    assert "event: done" in body


def test_side_effect_audit_preserved_when_later_round_fails(
    client: TestClient, monkeypatch
) -> None:
    stream_calls = 0

    async def _fake_stream(provider, model, messages, *, tools=None, **kwargs):
        nonlocal stream_calls
        stream_calls += 1
        if stream_calls == 1:
            yield {
                "type": "tool_call_delta",
                "index": 0,
                "id": "call_save",
                "name": "save_artifact",
                "arguments": json.dumps(
                    {"title": "审计成果", "content": "# 已落库", "series_title": "审计系列"},
                    ensure_ascii=False,
                ),
            }
            yield {"type": "finish", "reason": "tool_calls"}
            return
        raise RuntimeError("second round upstream failed")

    monkeypatch.setattr(model_service, "resolve_model", _resolve_stub)
    monkeypatch.setattr(model_service, "stream_chat", _fake_stream)

    task_id = _create_task(client)
    with client.stream(
        "POST", f"/api/v1/tasks/{task_id}/messages", json={"content": "保存后报错", "mode": "work"}
    ) as resp:
        body = "".join(resp.iter_text())

    assert "event: error" in body
    error_line = next(
        line for line in body.splitlines() if line.startswith("data: ") and '"artifacts"' in line
    )
    err_payload = json.loads(error_line.split("data: ", 1)[1])
    assert len(err_payload["artifacts"]) == 1
    assert len(err_payload["tools"]) == 1
    assert err_payload["tools"][0]["name"] == "save_artifact"
    assert err_payload["tools"][0]["ok"] is True

    series = client.get(f"/api/v1/tasks/{task_id}/artifact-series").json()
    assert len(series) == 1
    assert series[0]["title"] == "审计系列"


def test_chat_turn_architecture_guard() -> None:
    chat_turn_path = (
        pathlib.Path(__file__).resolve().parents[1]
        / "app"
        / "modules"
        / "conversation"
        / "chat_turn.py"
    )
    source = chat_turn_path.read_text(encoding="utf-8")
    forbidden = re.findall(r"deepseek|ollama|openai|inspect\.signature", source, flags=re.IGNORECASE)
    assert forbidden == [], f"chat_turn.py leaked vendor/reflection tokens: {forbidden}"

    tree = ast.parse(source)
    oversized = [
        (node.name, node.end_lineno - node.lineno + 1)
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.end_lineno is not None
        and (node.end_lineno - node.lineno + 1) >= 80
    ]
    assert oversized == [], f"chat_turn.py functions must be < 80 lines: {oversized}"
