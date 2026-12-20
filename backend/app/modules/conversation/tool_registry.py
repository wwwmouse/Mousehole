# 模块职责：统一工具注册表（合并内置受控工具与外部 MCP 白名单工具）。
# 规则：OpenAI/DeepSeek 工具名严格限制 ^[a-zA-Z0-9_-]{1,64}$；系统提示由此动态生成。
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any, Literal

from app.core.config import get_settings
from app.modules.mcp import service as mcp_service

ToolKind = Literal["builtin", "mcp"]
EffectivePolicy = Literal["allow", "ask"]

MAX_TOOL_NAME_LENGTH = 64


@dataclass(frozen=True, slots=True)
class RegisteredTool:
    exposed_name: str
    kind: ToolKind
    display_name: str
    description: str
    parameters: dict[str, Any]
    effective_policy: EffectivePolicy
    risk_level: str
    server_id: str | None = None
    server_name: str | None = None
    raw_tool_name: str = ""

    def to_openai_spec(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.exposed_name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def _slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip()).strip("_-")
    return cleaned or "tool"


def make_mcp_exposed_name(
    server_id: str,
    raw_tool_name: str,
    existing: set[str],
) -> str:
    """Encode an MCP tool into a collision-free OpenAI-compatible function name (<=64 chars)."""
    server_slug = _slugify(server_id)[:20]
    tool_slug = _slugify(raw_tool_name)
    candidate = f"mcp__{server_slug}__{tool_slug}"
    if len(candidate) <= MAX_TOOL_NAME_LENGTH and candidate not in existing:
        existing.add(candidate)
        return candidate
    digest = hashlib.sha256(f"{server_id}::{raw_tool_name}".encode("utf-8")).hexdigest()[:8]
    prefix = f"mcp__{server_slug[:16]}__"
    room = MAX_TOOL_NAME_LENGTH - len(prefix) - len(digest) - 1
    trimmed_tool = tool_slug[: max(1, room)].rstrip("_-")
    candidate = f"{prefix}{trimmed_tool}_{digest}"
    existing.add(candidate)
    return candidate


def normalize_parameters_schema(schema: dict[str, Any] | None) -> dict[str, Any]:
    """Ensure every tool parameter schema is a valid OpenAI object schema."""
    if not isinstance(schema, dict):
        return {"type": "object", "properties": {}, "required": []}
    normalized = dict(schema)
    normalized["type"] = "object"
    props = normalized.get("properties")
    normalized["properties"] = props if isinstance(props, dict) else {}
    req = normalized.get("required")
    if isinstance(req, list):
        normalized["required"] = [str(item) for item in req if str(item) in normalized["properties"]]
    else:
        normalized["required"] = []
    return normalized


class ToolRegistry:
    def __init__(
        self,
        tools: list[RegisteredTool],
        *,
        degraded_reason: str | None = None,
    ) -> None:
        self.tools = tools
        self.degraded_reason = degraded_reason
        self._by_name = {tool.exposed_name: tool for tool in tools}

    def get(self, exposed_name: str) -> RegisteredTool | None:
        return self._by_name.get(exposed_name)

    def has_mcp_tools(self) -> bool:
        return any(tool.kind == "mcp" for tool in self.tools)

    def openai_specs(self) -> list[dict[str, Any]]:
        return [tool.to_openai_spec() for tool in self.tools]

    def function_specs(self) -> list[dict[str, Any]]:
        """Provider-neutral alias for tool function schemas."""
        return self.openai_specs()

    def render_prompt(self) -> str:
        lines = ["你可以使用以下受控工具（由后端统一白名单 allowlist 执行）："]
        for tool in self.tools:
            properties = tool.parameters.get("properties") or {}
            required = set(tool.parameters.get("required") or [])
            params = []
            for field, meta in properties.items():
                desc = meta.get("description", "") if isinstance(meta, dict) else ""
                suffix = "（必填）" if field in required else ""
                params.append(f"{field}: {desc}{suffix}" if desc else f"{field}{suffix}")
            params_text = "；".join(params) if params else "无参数"
            tags: list[str] = []
            if tool.kind == "mcp" and tool.server_name:
                tags.append(f"外部连接器：{tool.server_name}")
            if tool.effective_policy == "ask":
                tags.append("需经用户审批后执行")
            tag_prefix = f"[{' · '.join(tags)}] " if tags else ""
            lines.append(
                f"- {tool.exposed_name}：{tag_prefix}{tool.description} 参数：{params_text}"
            )
        lines.append("工具调用必须使用原生 function calling，不要输出 <tool_call> 或其他文本标记。")
        if self.has_mcp_tools():
            lines.append(
                "外部工具严格受白名单与用户信任策略约束；标注「需经用户审批后执行」的工具会在执行前由用户确认，"
                "如用户拒绝或超时，请如实说明未执行，不要编造结果。"
            )
        else:
            lines.append("工具只能操作当前 Task，不能访问任意文件系统、Shell 或外部服务。")
        return "\n".join(lines)


def build_tool_registry(
    builtin_specs: list[dict[str, Any]],
    mcp_server_ids: list[str] | None = None,
) -> ToolRegistry:
    tools: list[RegisteredTool] = []
    existing_names: set[str] = set()
    for spec in builtin_specs:
        fn = spec["function"]
        name = fn["name"]
        existing_names.add(name)
        tools.append(
            RegisteredTool(
                exposed_name=name,
                kind="builtin",
                display_name=name,
                description=fn["description"],
                parameters=fn["parameters"],
                effective_policy="allow",
                risk_level="safe",
                raw_tool_name=name,
            )
        )

    degraded_reason: str | None = None
    max_mcp = max(0, int(get_settings().mcp_max_active_tools))
    mcp_entries = mcp_service.list_callable_tools(mcp_server_ids) if max_mcp > 0 else []
    if len(mcp_entries) > max_mcp:
        degraded_reason = (
            f"已启用的外部 MCP 工具共 {len(mcp_entries)} 个，"
            f"超过单轮上限 {max_mcp} 个，已按连接器顺序截断"
        )
        mcp_entries = mcp_entries[:max_mcp]

    for entry in mcp_entries:
        server_id = str(entry["server_id"])
        server_name = str(entry["server_name"])
        raw_name = str(entry["raw_tool_name"])
        exposed = make_mcp_exposed_name(server_id, raw_name, existing_names)
        policy: EffectivePolicy = "allow" if entry.get("effective_policy") == "allow" else "ask"
        raw_desc = str(entry.get("description") or "").strip() or f"来自「{server_name}」的外部工具 {raw_name}"
        tools.append(
            RegisteredTool(
                exposed_name=exposed,
                kind="mcp",
                display_name=raw_name,
                description=raw_desc,
                parameters=normalize_parameters_schema(entry.get("input_schema")),
                effective_policy=policy,
                risk_level=str(entry.get("risk_level") or "unknown"),
                server_id=server_id,
                server_name=server_name,
                raw_tool_name=raw_name,
            )
        )

    return ToolRegistry(tools, degraded_reason=degraded_reason)
