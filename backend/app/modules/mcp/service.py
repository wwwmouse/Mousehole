# 模块职责：MCP Server 管理的公开 Service（CRUD、测试与工具发现、策略更新、受控调用）。
from __future__ import annotations

import logging
import time
from typing import Any

from app.core.config import get_settings
from app.modules.mcp import client as mcp_client
from app.modules.mcp import config as mcp_config
from app.modules.mcp import presets as mcp_presets
from app.modules.mcp.schemas import (
    McpPresetRead,
    McpServerCreate,
    McpServerRead,
    McpServerUpdate,
    McpTestResult,
    ToolPolicy,
)
from app.shared.exceptions import ConflictError, NotFoundError, UnprocessableError

logger = logging.getLogger("mousehole.mcp")


def list_presets() -> list[McpPresetRead]:
    return mcp_presets.list_presets()


def list_servers() -> list[McpServerRead]:
    return [mcp_config.to_public_server(item) for item in mcp_config.list_raw_servers()]


def _require_raw_server(server_id: str) -> dict[str, Any]:
    raw = mcp_config.get_raw_server(server_id)
    if raw is None:
        raise NotFoundError("未找到指定的 MCP 连接器", details={"server_id": server_id})
    return raw


def get_server(server_id: str) -> McpServerRead:
    return mcp_config.to_public_server(_require_raw_server(server_id))


def create_server(payload: McpServerCreate) -> McpServerRead:
    existing = mcp_config.list_raw_servers()
    if any(str(item.get("name") or "").strip().casefold() == payload.name.casefold() for item in existing):
        raise ConflictError(
            f"连接器名称「{payload.name}」已存在",
            details={"name": payload.name},
        )
    existing_ids = {str(item["id"]) for item in existing}
    server_id = mcp_config.make_server_id(payload.name, existing_ids)
    now = mcp_config.utc_now_iso()
    record: dict[str, Any] = {
        "id": server_id,
        "name": payload.name,
        "description": payload.description,
        "transport": payload.transport,
        "enabled": payload.enabled,
        "url": payload.url if payload.transport == "streamable_http" else None,
        "headers": mcp_config.merge_secret_map({}, payload.headers)
        if payload.transport == "streamable_http"
        else {},
        "command": payload.command if payload.transport == "stdio" else None,
        "args": payload.args if payload.transport == "stdio" else [],
        "env": mcp_config.merge_secret_map({}, payload.env)
        if payload.transport == "stdio"
        else {},
        "timeout_seconds": payload.timeout_seconds,
        "tool_policies": {},
        "cached_tools": [],
        "last_checked_at": None,
        "last_error": None,
        "created_at": now,
        "updated_at": now,
    }
    mcp_config.save_server(record)
    return mcp_config.to_public_server(record)


def update_server(server_id: str, payload: McpServerUpdate) -> McpServerRead:
    record = dict(_require_raw_server(server_id))
    if payload.name is not None:
        existing = mcp_config.list_raw_servers()
        if any(
            item["id"] != server_id
            and str(item.get("name") or "").strip().casefold() == payload.name.casefold()
            for item in existing
        ):
            raise ConflictError(
                f"连接器名称「{payload.name}」已存在",
                details={"name": payload.name},
            )
        record["name"] = payload.name
    if payload.description is not None:
        record["description"] = payload.description
    if payload.enabled is not None:
        record["enabled"] = payload.enabled
    if payload.timeout_seconds is not None:
        record["timeout_seconds"] = payload.timeout_seconds

    target_transport = payload.transport or record.get("transport") or "streamable_http"
    record["transport"] = target_transport

    if target_transport == "streamable_http":
        if payload.url is not None:
            record["url"] = payload.url.strip() or None
        if not record.get("url"):
            raise UnprocessableError("Streamable HTTP 模式必须填写 URL")
        record["headers"] = mcp_config.merge_secret_map(
            record.get("headers"),
            payload.headers,
            payload.clear_headers,
        )
        record["command"] = None
        record["args"] = []
        record["env"] = {}
    else:
        if payload.command is not None:
            record["command"] = payload.command.strip() or None
        if not record.get("command"):
            raise UnprocessableError("stdio 模式必须填写启动命令")
        if payload.args is not None:
            record["args"] = payload.args
        record["env"] = mcp_config.merge_secret_map(
            record.get("env"),
            payload.env,
            payload.clear_env,
        )
        record["url"] = None
        record["headers"] = {}

    record["updated_at"] = mcp_config.utc_now_iso()
    mcp_config.save_server(record)
    return mcp_config.to_public_server(record)


def delete_server(server_id: str) -> None:
    if not mcp_config.delete_server(server_id):
        raise NotFoundError("未找到指定的 MCP 连接器", details={"server_id": server_id})


def update_tool_policy(
    server_id: str, tool_name: str, policy: ToolPolicy | None
) -> McpServerRead:
    record = dict(_require_raw_server(server_id))
    known_names = {
        str(item.get("name") or "").strip()
        for item in (record.get("cached_tools") or [])
        if isinstance(item, dict)
    }
    if tool_name not in known_names:
        raise NotFoundError(
            f"连接器中未发现工具「{tool_name}」，请先执行测试并发现",
            details={"server_id": server_id, "tool_name": tool_name},
        )
    policies = dict(record.get("tool_policies") or {})
    if policy is None:
        policies.pop(tool_name, None)
    else:
        policies[tool_name] = policy
    record["tool_policies"] = policies
    record["updated_at"] = mcp_config.utc_now_iso()
    mcp_config.save_server(record)
    return mcp_config.to_public_server(record)


async def test_and_discover(server_id: str) -> McpTestResult:
    record = dict(_require_raw_server(server_id))
    timeout = float(
        record.get("timeout_seconds") or get_settings().mcp_connect_timeout_seconds
    )
    started = time.monotonic()
    try:
        discovered = await mcp_client.discover_tools(record, timeout=timeout)
        latency_ms = int((time.monotonic() - started) * 1000)
        record["cached_tools"] = discovered
        record["last_checked_at"] = mcp_config.utc_now_iso()
        record["last_error"] = None
        record["updated_at"] = record["last_checked_at"]
        mcp_config.save_server(record)
        public = mcp_config.to_public_server(record)
        return McpTestResult(
            ok=True,
            message=f"连接成功，发现 {len(public.tools)} 个工具（{latency_ms} ms）",
            latency_ms=latency_ms,
            tool_count=len(public.tools),
            tools=public.tools,
            server=public,
        )
    except Exception as exc:  # noqa: BLE001 - explicit failure recorded & returned
        latency_ms = int((time.monotonic() - started) * 1000)
        friendly = mcp_client.format_mcp_error(record, exc)
        logger.warning(
            "mcp server %s discovery failed (%s): %s",
            server_id,
            exc.__class__.__name__,
            friendly,
        )
        record["last_checked_at"] = mcp_config.utc_now_iso()
        record["last_error"] = friendly
        record["updated_at"] = record["last_checked_at"]
        mcp_config.save_server(record)
        public = mcp_config.to_public_server(record)
        return McpTestResult(
            ok=False,
            message=friendly,
            latency_ms=latency_ms,
            tool_count=len(public.tools),
            tools=public.tools,
            server=public,
        )


def list_callable_tools(server_ids: list[str] | None = None) -> list[dict[str, Any]]:
    """Return enabled MCP tools (excluding disabled servers and deny-listed tools)."""
    allow_ids = set(server_ids) if server_ids is not None else None
    result: list[dict[str, Any]] = []
    for raw in mcp_config.list_raw_servers():
        if not raw.get("enabled", True):
            continue
        server_id = str(raw["id"])
        if allow_ids is not None and server_id not in allow_ids:
            continue
        server_name = str(raw.get("name") or server_id)
        for tool in mcp_config.build_tool_reads(raw):
            if tool.effective_policy == "deny":
                continue
            result.append(
                {
                    "server_id": server_id,
                    "server_name": server_name,
                    "raw_tool_name": tool.name,
                    "description": tool.description,
                    "input_schema": tool.input_schema,
                    "annotations": tool.annotations.model_dump(),
                    "effective_policy": tool.effective_policy,
                    "risk_level": tool.risk_level,
                }
            )
    return result


def resolve_live_tool_policy(
    server_id: str,
    raw_tool_name: str,
) -> tuple[str | None, str | None]:
    """Read live MCP server/tool state right before execution.

    Returns ``(effective_policy, error_summary)``. When the server or tool is
    missing/disabled, ``effective_policy`` is ``None`` and ``error_summary``
    explains why execution must be refused.
    """
    raw = mcp_config.get_raw_server(server_id)
    if raw is None:
        return None, f"外部连接器「{server_id}」不存在或已删除"
    if not raw.get("enabled", True):
        return None, f"外部连接器「{raw.get('name', server_id)}」已停用"
    tools = {item.name: item for item in mcp_config.build_tool_reads(raw)}
    tool_meta = tools.get(raw_tool_name)
    if tool_meta is None:
        return None, f"工具「{raw_tool_name}」不在连接器白名单中"
    if tool_meta.effective_policy == "deny":
        return "deny", f"工具「{raw_tool_name}」已被禁用"
    return tool_meta.effective_policy, None


async def execute_mcp_tool(
    server_id: str,
    raw_tool_name: str,
    arguments: dict[str, Any],
    *,
    approved: bool = False,
) -> dict[str, Any]:
    live_policy, deny_reason = resolve_live_tool_policy(server_id, raw_tool_name)
    if live_policy is None or live_policy == "deny":
        return {
            "ok": False,
            "summary": deny_reason or f"工具「{raw_tool_name}」已被禁用",
            "content": "",
            "is_error": True,
            "truncated": False,
        }
    if live_policy == "ask" and not approved:
        return {
            "ok": False,
            "summary": f"工具「{raw_tool_name}」当前策略需要人工审批后才能执行",
            "content": "",
            "is_error": True,
            "truncated": False,
            "requires_approval": True,
        }
    raw = mcp_config.get_raw_server(server_id)
    if raw is None:
        return {
            "ok": False,
            "summary": f"外部连接器「{server_id}」不存在或已删除",
            "content": "",
            "is_error": True,
            "truncated": False,
        }

    settings = get_settings()
    timeout = float(raw.get("timeout_seconds") or settings.mcp_tool_timeout_seconds)
    try:
        return await mcp_client.call_tool(
            raw,
            raw_tool_name,
            arguments,
            timeout=timeout,
            max_chars=settings.mcp_tool_result_max_chars,
        )
    except Exception as exc:  # noqa: BLE001 - tool failure must be reported cleanly
        friendly = mcp_client.format_mcp_error(raw, exc)
        logger.warning(
            "mcp tool call failed (%s/%s, %s): %s",
            server_id,
            raw_tool_name,
            exc.__class__.__name__,
            friendly,
        )
        return {
            "ok": False,
            "summary": friendly,
            "content": "",
            "is_error": True,
            "truncated": False,
        }
