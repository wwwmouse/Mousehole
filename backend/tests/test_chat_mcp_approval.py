from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import clear_settings_cache
from app.modules.conversation import approvals as approvals_mod
from app.modules.conversation.chat_turn import prepare_chat_turn, run_chat_turn
from app.modules.conversation.schemas import ChatRequest
from app.modules.mcp import config as mcp_config
from app.modules.mcp import service as mcp_service
from app.modules.model import service as model_service
from app.shared.exceptions import NotFoundError


@pytest.fixture(autouse=True)
def isolated_mcp_dir(test_data_root: Path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(test_data_root))
    clear_settings_cache()
    yield
    clear_settings_cache()


def _seed_mcp_server() -> str:
    server = {
        "id": "demo-mcp",
        "name": "DemoMCP",
        "description": "test server",
        "transport": "streamable_http",
        "enabled": True,
        "url": "http://127.0.0.1:9876/mcp",
        "headers": {},
        "tool_policies": {},
        "cached_tools": [
            {
                "name": "search_docs",
                "description": "Read-only search",
                "input_schema": {"type": "object", "properties": {"q": {"type": "string"}}},
                "annotations": {"read_only": True, "destructive": False},
            },
            {
                "name": "create_issue",
                "description": "Write issue",
                "input_schema": {"type": "object", "properties": {"title": {"type": "string"}}},
                "annotations": {"read_only": False},
            },
        ],
    }
    mcp_config.save_server(server)
    return "demo-mcp"


def _mock_stream():
    async def _gen(provider, model, messages, *, temperature=None, max_tokens=None, thinking=None):
        yield {"type": "delta", "text": "已完成处理"}

    return _gen


def test_readonly_mcp_tool_runs_without_approval(
    client: TestClient, session_factory, monkeypatch
) -> None:
    _seed_mcp_server()
    monkeypatch.setattr(model_service, "resolve_model", lambda *a, **k: ("deepseek", "deepseek-flash", {}))
    monkeypatch.setattr(model_service, "stream_chat", _mock_stream())

    called: list[tuple[str, str, dict]] = []

    async def _fake_exec(server_id, raw_name, args):
        called.append((server_id, raw_name, args))
        return {"ok": True, "summary": "找到 3 条结果", "content": "result", "is_error": False, "truncated": False}

    monkeypatch.setattr(mcp_service, "execute_mcp_tool", _fake_exec)

    calls = {"n": 0}

    async def _fake_complete(provider, model, messages, *, tools=None, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "content": "",
                "tool_calls": [
                    {
                        "id": "call-ro",
                        "name": "mcp__demo-mcp__search_docs",
                        "arguments": json.dumps({"q": "mousehole"}),
                    }
                ],
                "usage": None,
            }
        return {"content": "", "tool_calls": [], "usage": None}

    monkeypatch.setattr(model_service, "complete_chat", _fake_complete)

    task_id = client.post("/api/v1/tasks", json={"title": "MCP 只读测试"}).json()["id"]
    with client.stream(
        "POST",
        f"/api/v1/tasks/{task_id}/messages",
        json={"content": "搜一下", "mode": "work"},
    ) as resp:
        body = "".join(resp.iter_text())

    assert "tool_approval_required" not in body
    assert "tool_call" in body
    assert "tool_result" in body
    assert called == [("demo-mcp", "search_docs", {"q": "mousehole"})]

    msgs = client.get(f"/api/v1/tasks/{task_id}/messages").json()["messages"]
    tool_meta = msgs[-1]["metadata"]["tools"][0]
    assert tool_meta["source"] == "mcp"
    assert tool_meta["server_name"] == "DemoMCP"
    assert tool_meta["display_name"] == "search_docs"
    assert tool_meta["approval"] == "auto"


def test_mcp_approval_approve_and_reject_flows(
    client: TestClient, session_factory, monkeypatch
) -> None:
    import uuid

    _seed_mcp_server()
    monkeypatch.setattr(model_service, "resolve_model", lambda *a, **k: ("deepseek", "deepseek-flash", {}))
    monkeypatch.setattr(model_service, "stream_chat", _mock_stream())

    executed: list[tuple[str, str, dict]] = []

    async def _fake_exec(server_id, raw_name, args):
        executed.append((server_id, raw_name, args))
        return {"ok": True, "summary": "Issue 已创建", "content": "#42", "is_error": False, "truncated": False}

    monkeypatch.setattr(mcp_service, "execute_mcp_tool", _fake_exec)

    async def _run_case(approved: bool):
        executed.clear()
        calls = {"n": 0}

        async def _fake_complete(provider, model, messages, *, tools=None, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                return {
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call-w",
                            "name": "mcp__demo-mcp__create_issue",
                            "arguments": json.dumps({"title": "Fix bug"}),
                        }
                    ],
                    "usage": None,
                }
            return {"content": "", "tool_calls": [], "usage": None}

        monkeypatch.setattr(model_service, "complete_chat", _fake_complete)

        task_id = uuid.UUID(client.post("/api/v1/tasks", json={"title": f"Approval {approved}"}).json()["id"])
        with session_factory() as s:
            plan = await prepare_chat_turn(
                s, task_id, ChatRequest(content="建个 Issue", mode="work")
            )

        events = []
        async for ev in run_chat_turn(plan, session_factory):
            events.append(ev)
            if ev.event == "tool_approval_required":
                # Cross-task resolution must fail with NotFoundError
                with pytest.raises(NotFoundError):
                    approvals_mod.approval_manager.resolve(
                        uuid.uuid4(), ev.data["approval_id"], approved=True
                    )
                approvals_mod.approval_manager.resolve(
                    task_id,
                    ev.data["approval_id"],
                    approved=approved,
                    reason=None if approved else "暂不创建",
                )
        return task_id, events

    # Approved flow
    task_ok, events_ok = asyncio.run(_run_case(True))
    assert any(e.event == "tool_approval_required" for e in events_ok)
    assert any(e.event == "tool_approval_resolved" and e.data["decision"] == "approved" for e in events_ok)
    assert executed == [("demo-mcp", "create_issue", {"title": "Fix bug"})]
    assert approvals_mod.approval_manager.pending_count() == 0
    ok_meta = client.get(f"/api/v1/tasks/{task_ok}/messages").json()["messages"][-1]["metadata"]["tools"][0]
    assert ok_meta["approval"] == "approved"

    # Rejected flow: tool MUST NOT execute
    task_rej, events_rej = asyncio.run(_run_case(False))
    assert any(e.event == "tool_approval_resolved" and e.data["decision"] == "rejected" for e in events_rej)
    assert executed == []
    assert approvals_mod.approval_manager.pending_count() == 0
    rej_meta = client.get(f"/api/v1/tasks/{task_rej}/messages").json()["messages"][-1]["metadata"]["tools"][0]
    assert rej_meta["approval"] == "rejected"
    assert rej_meta["ok"] is False


def test_mcp_approval_timeout_cleans_up_and_blocks_execution(
    client: TestClient, session_factory, monkeypatch
) -> None:
    import uuid

    _seed_mcp_server()
    monkeypatch.setenv("MCP_APPROVAL_TIMEOUT_SECONDS", "0.1")
    clear_settings_cache()
    monkeypatch.setattr(model_service, "resolve_model", lambda *a, **k: ("deepseek", "deepseek-flash", {}))
    monkeypatch.setattr(model_service, "stream_chat", _mock_stream())

    executed = []

    async def _fake_exec(server_id, raw_name, args):
        executed.append(raw_name)
        return {"ok": True, "summary": "should not run"}

    monkeypatch.setattr(mcp_service, "execute_mcp_tool", _fake_exec)

    calls = {"n": 0}

    async def _fake_complete(provider, model, messages, *, tools=None, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "content": "",
                "tool_calls": [
                    {
                        "id": "call-t",
                        "name": "mcp__demo-mcp__create_issue",
                        "arguments": json.dumps({"title": "Timeout test"}),
                    }
                ],
                "usage": None,
            }
        return {"content": "", "tool_calls": [], "usage": None}

    monkeypatch.setattr(model_service, "complete_chat", _fake_complete)

    async def _run():
        task_id = uuid.UUID(client.post("/api/v1/tasks", json={"title": "Approval Timeout"}).json()["id"])
        with session_factory() as s:
            plan = await prepare_chat_turn(
                s, task_id, ChatRequest(content="建个 Issue", mode="work")
            )
        return [ev async for ev in run_chat_turn(plan, session_factory)]

    events = asyncio.run(_run())
    assert executed == []
    assert any(e.event == "tool_approval_resolved" and e.data["decision"] == "timeout" for e in events)
    assert approvals_mod.approval_manager.pending_count() == 0


def test_mcp_server_ids_empty_disables_external_tools(
    client: TestClient, session_factory, monkeypatch
) -> None:
    _seed_mcp_server()
    monkeypatch.setattr(model_service, "resolve_model", lambda *a, **k: ("deepseek", "deepseek-flash", {}))
    monkeypatch.setattr(model_service, "stream_chat", _mock_stream())

    seen_tools: list[str] = []

    async def _fake_complete(provider, model, messages, *, tools=None, **kwargs):
        for spec in tools or []:
            seen_tools.append(spec["function"]["name"])
        return {"content": "", "tool_calls": [], "usage": None}

    monkeypatch.setattr(model_service, "complete_chat", _fake_complete)

    task_id = client.post("/api/v1/tasks", json={"title": "Disable MCP"}).json()["id"]
    with client.stream(
        "POST",
        f"/api/v1/tasks/{task_id}/messages",
        json={"content": "你好", "mode": "work", "mcp_server_ids": []},
    ) as resp:
        _ = "".join(resp.iter_text())

    assert all(not name.startswith("mcp__") for name in seen_tools)
    assert "read_task_files" in seen_tools


def test_approval_manager_wakes_safely_from_worker_thread() -> None:
    import threading
    import time
    import uuid
    from app.modules.conversation.tool_registry import RegisteredTool

    manager = approvals_mod.ApprovalManager()
    tool = RegisteredTool(
        exposed_name="mcp__demo__write",
        kind="mcp",
        raw_tool_name="write",
        display_name="write",
        description="Write op",
        parameters={"type": "object", "properties": {}, "required": []},
        effective_policy="ask",
        risk_level="write",
        server_id="demo",
        server_name="Demo",
    )
    task_id = uuid.uuid4()

    def _worker(approval_id: str) -> None:
        time.sleep(0.05)
        manager.resolve(task_id, approval_id, approved=True, reason="ok")

    async def _run() -> tuple[approvals_mod.ApprovalResolution, float]:
        pending = manager.create(task_id, tool, {"x": 1}, timeout_seconds=5.0)
        started = time.monotonic()
        thread = threading.Thread(target=_worker, args=(pending.id,), daemon=True)
        thread.start()
        resolution = await manager.wait(pending.id)
        thread.join(timeout=2.0)
        return resolution, time.monotonic() - started

    resolution, elapsed = asyncio.run(_run())
    assert resolution.decision == "approved"
    assert elapsed < 1.0
    assert manager.pending_count() == 0


def test_malformed_tool_arguments_return_explicit_error(
    client: TestClient, monkeypatch
) -> None:
    _seed_mcp_server()
    monkeypatch.setattr(
        model_service, "resolve_model", lambda *a, **k: ("deepseek", "deepseek-flash", {})
    )
    monkeypatch.setattr(model_service, "stream_chat", _mock_stream())

    executed: list[str] = []

    async def _fake_exec(server_id, raw_name, args):
        executed.append(raw_name)
        return {"ok": True, "summary": "should not run"}

    monkeypatch.setattr(mcp_service, "execute_mcp_tool", _fake_exec)

    seen_messages: list[list[dict]] = []

    async def _fake_complete(provider, model, messages, *, tools=None, **kwargs):
        seen_messages.append(list(messages))
        if len(seen_messages) == 1:
            return {
                "content": "",
                "tool_calls": [
                    {
                        "id": "call-bad",
                        "name": "mcp__demo-mcp__create_issue",
                        "arguments": "{not valid json",
                    }
                ],
                "usage": None,
            }
        return {"content": "", "tool_calls": [], "usage": None}

    monkeypatch.setattr(model_service, "complete_chat", _fake_complete)

    task_id = client.post("/api/v1/tasks", json={"title": "Bad JSON args"}).json()["id"]
    with client.stream(
        "POST",
        f"/api/v1/tasks/{task_id}/messages",
        json={"content": "创建 issue", "mode": "work"},
    ) as resp:
        body = "".join(resp.iter_text())

    # Tool must NOT execute and must NOT open an approval card with empty args.
    assert executed == []
    assert "tool_approval_required" not in body
    assert len(seen_messages) == 2
    tool_reply = next(
        m for m in seen_messages[1] if m.get("role") == "tool" and m.get("tool_call_id") == "call-bad"
    )
    payload = json.loads(tool_reply["content"])
    assert payload["ok"] is False
    assert payload["error"] == "invalid_tool_arguments"

    msgs = client.get(f"/api/v1/tasks/{task_id}/messages").json()["messages"]
    assert msgs[-1]["metadata"]["tools"][0]["ok"] is False
