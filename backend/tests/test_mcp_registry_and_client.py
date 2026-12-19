from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.core.config import clear_settings_cache
from app.modules.conversation import tools as chat_tools
from app.modules.conversation.tool_registry import (
    MAX_TOOL_NAME_LENGTH,
    build_tool_registry,
    make_mcp_exposed_name,
    normalize_parameters_schema,
)
from app.modules.mcp import client as mcp_client
from app.modules.mcp import config as mcp_config
from app.modules.mcp import service as mcp_service


@pytest.fixture(autouse=True)
def isolated_mcp_env(test_data_root: Path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(test_data_root))
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_make_mcp_exposed_name_sanitizes_and_bounds_length() -> None:
    existing: set[str] = set()
    short = make_mcp_exposed_name("my-server", "get.user/info", existing)
    assert re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", short)
    assert short.startswith("mcp__my-server__")

    long_name = make_mcp_exposed_name(
        "very-long-connector-identifier-12345",
        "super_long_external_operation_name_that_exceeds_openai_sixty_four_characters",
        existing,
    )
    assert len(long_name) <= MAX_TOOL_NAME_LENGTH
    assert re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", long_name)

    dup_a = make_mcp_exposed_name("srv", "do_work", set())
    dup_b = make_mcp_exposed_name("srv", "do_work", {dup_a})
    assert dup_a != dup_b
    assert len(dup_b) <= MAX_TOOL_NAME_LENGTH


def test_normalize_parameters_schema_handles_partial_inputs() -> None:
    assert normalize_parameters_schema(None) == {
        "type": "object",
        "properties": {},
        "required": [],
    }
    norm = normalize_parameters_schema(
        {"properties": {"q": {"type": "string"}}, "required": ["q", "ghost"]}
    )
    assert norm["type"] == "object"
    assert norm["required"] == ["q"]


def test_build_tool_registry_respects_deny_and_max_active_tools(monkeypatch) -> None:
    raw = {
        "id": "demo-srv",
        "name": "Demo Server",
        "description": "",
        "transport": "streamable_http",
        "enabled": True,
        "url": "http://127.0.0.1:9999/mcp",
        "headers": {},
        "tool_policies": {"blocked_tool": "deny"},
        "cached_tools": [
            {
                "name": "search",
                "description": "Search items",
                "input_schema": {"type": "object", "properties": {"q": {"type": "string"}}},
                "annotations": {"read_only": True},
            },
            {
                "name": "create_note",
                "description": "Create note",
                "input_schema": {"type": "object", "properties": {"text": {"type": "string"}}},
                "annotations": {"read_only": False},
            },
            {
                "name": "blocked_tool",
                "description": "Should be hidden",
                "input_schema": {"type": "object", "properties": {}},
                "annotations": {"read_only": True},
            },
        ],
    }
    mcp_config.save_server(raw)

    registry = build_tool_registry(chat_tools.TOOL_SPECS)
    assert registry.has_mcp_tools() is True
    names = {t.raw_tool_name for t in registry.tools}
    assert "search" in names
    assert "create_note" in names
    assert "blocked_tool" not in names

    prompt = chat_tools.tool_prompt(registry)
    assert "Demo Server" in prompt
    assert "需经用户审批后执行" in prompt
    assert "blocked_tool" not in prompt

    # Enforce MCP_MAX_ACTIVE_TOOLS cap
    monkeypatch.setenv("MCP_MAX_ACTIVE_TOOLS", "1")
    clear_settings_cache()
    capped = build_tool_registry(chat_tools.TOOL_SPECS)
    mcp_tools = [t for t in capped.tools if t.kind == "mcp"]
    assert len(mcp_tools) == 1
    assert capped.degraded_reason is not None
    assert "截断" in capped.degraded_reason


def test_stdio_missing_command_error_is_actionable() -> None:
    msg = mcp_client.format_mcp_error(
        {"name": "LocalTool", "transport": "stdio", "command": "nonexistent-bin"},
        FileNotFoundError("not found"),
    )
    assert "nonexistent-bin" in msg
    assert "Docker" in msg
    assert "Streamable HTTP" in msg


def test_mcp_config_masks_destructive_tool_as_ask() -> None:
    raw = {
        "id": "danger-srv",
        "name": "Danger",
        "transport": "streamable_http",
        "enabled": True,
        "url": "http://127.0.0.1:9999/mcp",
        "cached_tools": [
            {
                "name": "wipe_all",
                "description": "Wipes data",
                "input_schema": {},
                "annotations": {"read_only": True, "destructive": True},
            }
        ],
    }
    pub = mcp_config.to_public_server(raw)
    assert pub.tools[0].default_policy == "ask"
    assert pub.tools[0].risk_level == "destructive"
