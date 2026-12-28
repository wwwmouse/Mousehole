# 模块职责：MCP Server 配置的原子读写、工具策略推导与密钥掩码（不入 Git）。
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from app.core.config import get_settings
from app.modules.mcp.schemas import (
    DefaultToolPolicy,
    McpDiscoveredToolRead,
    McpServerRead,
    McpToolAnnotations,
    RiskLevel,
    ToolPolicy,
)

CONFIG_FILENAME = "mcp_config.json"
_CONFIG_LOCK = threading.RLock()
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "host.docker.internal"})


def _is_posix() -> bool:
    return os.name == "posix"


def _chmod_private(path: Path) -> None:
    if _is_posix():
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def tighten_config_permissions() -> None:
    """Tighten existing mcp_config.json permissions to 0600 on POSIX startups."""
    path = config_path()
    if path.exists():
        _chmod_private(path)


def mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "••••••••"
    return f"••••••••{value[-4:]}"


def config_path() -> Path:
    """Dynamically resolve mcp_config.json from current settings (test-safe)."""
    return get_settings().data_dir / CONFIG_FILENAME


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_raw_doc() -> dict[str, Any]:
    path = config_path()
    if not path.exists():
        return {"servers": []}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"servers": []}
    if not isinstance(raw, dict):
        return {"servers": []}
    servers = raw.get("servers")
    if not isinstance(servers, list):
        return {"servers": []}
    return raw


def _save_raw_doc(doc: dict[str, Any]) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(doc, ensure_ascii=False, indent=2)
    fd, temp_str = tempfile.mkstemp(
        dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp"
    )
    temp = Path(temp_str)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
        _chmod_private(temp)
        os.replace(temp, path)
        _chmod_private(path)
    except Exception:
        temp.unlink(missing_ok=True)
        raise


def list_raw_servers() -> list[dict[str, Any]]:
    doc = _load_raw_doc()
    return [item for item in doc.get("servers", []) if isinstance(item, dict) and item.get("id")]


def get_raw_server(server_id: str) -> dict[str, Any] | None:
    for item in list_raw_servers():
        if item.get("id") == server_id:
            return item
    return None


def save_server(server_dict: dict[str, Any]) -> dict[str, Any]:
    with _CONFIG_LOCK:
        doc = _load_raw_doc()
        servers: list[dict[str, Any]] = [
            item for item in doc.get("servers", []) if isinstance(item, dict)
        ]
        target_id = server_dict["id"]
        for index, existing in enumerate(servers):
            if existing.get("id") == target_id:
                servers[index] = server_dict
                break
        else:
            servers.append(server_dict)
        doc["servers"] = servers
        _save_raw_doc(doc)
        return server_dict


def delete_server(server_id: str) -> bool:
    with _CONFIG_LOCK:
        doc = _load_raw_doc()
        servers: list[dict[str, Any]] = [
            item for item in doc.get("servers", []) if isinstance(item, dict)
        ]
        filtered = [item for item in servers if item.get("id") != server_id]
        if len(filtered) == len(servers):
            return False
        doc["servers"] = filtered
        _save_raw_doc(doc)
        return True


def make_server_id(name: str, existing_ids: set[str]) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")[:24]
    if not slug:
        slug = "mcp"
    candidate = slug
    if candidate not in existing_ids:
        return candidate
    suffix = uuid.uuid4().hex[:6]
    return f"{slug[:17]}-{suffix}"


def merge_secret_map(
    existing: dict[str, str] | None,
    incoming: dict[str, str] | None,
    clear_keys: list[str] | None = None,
) -> dict[str, str]:
    merged: dict[str, str] = {
        str(k).strip(): str(v)
        for k, v in (existing or {}).items()
        if str(k).strip()
    }
    if incoming is not None:
        for raw_key, raw_value in incoming.items():
            key = str(raw_key).strip()
            if not key:
                continue
            val = str(raw_value).strip()
            # Blank value on update preserves existing stored secret.
            if val:
                merged[key] = val
    for raw_key in clear_keys or []:
        key = str(raw_key).strip()
        if key:
            merged.pop(key, None)
    return merged


def normalize_annotations(raw: Any) -> McpToolAnnotations:
    if isinstance(raw, McpToolAnnotations):
        return raw
    if not isinstance(raw, dict):
        return McpToolAnnotations()
    return McpToolAnnotations(
        read_only=raw.get("read_only")
        if raw.get("read_only") is not None
        else raw.get("readOnlyHint"),
        destructive=raw.get("destructive")
        if raw.get("destructive") is not None
        else raw.get("destructiveHint"),
        idempotent=raw.get("idempotent")
        if raw.get("idempotent") is not None
        else raw.get("idempotentHint"),
        open_world=raw.get("open_world")
        if raw.get("open_world") is not None
        else raw.get("openWorldHint"),
    )


def derive_risk_level(annotations: McpToolAnnotations) -> RiskLevel:
    if annotations.destructive is True:
        return "destructive"
    if annotations.read_only is True:
        return "read_only"
    if annotations.read_only is False:
        return "write"
    return "unknown"


def _is_external_remote_server(raw_server: dict[str, Any]) -> bool:
    if raw_server.get("transport") == "stdio":
        return False
    raw_url = str(raw_server.get("url") or "").strip()
    if not raw_url:
        return True
    hostname = (urlsplit(raw_url).hostname or "").strip().lower()
    return hostname not in _LOOPBACK_HOSTS


def derive_default_policy(
    annotations: McpToolAnnotations,
    *,
    is_external_remote: bool = False,
) -> DefaultToolPolicy:
    # Conservative default: only local, closed-world (openWorldHint != true),
    # explicitly read-only & non-destructive tools pass automatically; external
    # or open-world tools require human approval to prevent prompt-injection exfiltration.
    if (
        annotations.read_only is True
        and annotations.destructive is not True
        and annotations.open_world is not True
        and not is_external_remote
    ):
        return "allow"
    return "ask"


def build_tool_reads(raw_server: dict[str, Any]) -> list[McpDiscoveredToolRead]:
    policies: dict[str, Any] = raw_server.get("tool_policies") or {}
    cached_tools = raw_server.get("cached_tools") or []
    is_external_remote = _is_external_remote_server(raw_server)
    result: list[McpDiscoveredToolRead] = []
    for item in cached_tools:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        annotations = normalize_annotations(item.get("annotations"))
        default_policy = derive_default_policy(
            annotations, is_external_remote=is_external_remote
        )
        raw_override = policies.get(name)
        override_policy: ToolPolicy | None = (
            raw_override if raw_override in ("allow", "ask", "deny") else None
        )
        effective_policy: ToolPolicy = override_policy or default_policy
        schema = item.get("input_schema")
        result.append(
            McpDiscoveredToolRead(
                name=name,
                description=str(item.get("description") or "").strip(),
                input_schema=schema if isinstance(schema, dict) else {},
                annotations=annotations,
                default_policy=default_policy,
                override_policy=override_policy,
                effective_policy=effective_policy,
                risk_level=derive_risk_level(annotations),
            )
        )
    return result


def to_public_server(raw_server: dict[str, Any]) -> McpServerRead:
    tools = build_tool_reads(raw_server)
    enabled_tools = sum(1 for item in tools if item.effective_policy != "deny")
    headers = raw_server.get("headers") or {}
    env = raw_server.get("env") or {}
    return McpServerRead(
        id=str(raw_server["id"]),
        name=str(raw_server.get("name") or raw_server["id"]),
        description=str(raw_server.get("description") or ""),
        transport="stdio" if raw_server.get("transport") == "stdio" else "streamable_http",
        enabled=bool(raw_server.get("enabled", True)),
        url=raw_server.get("url"),
        headers_masked={
            str(k): mask_secret(str(v))
            for k, v in headers.items()
            if str(k).strip()
        },
        command=raw_server.get("command"),
        args=[str(arg) for arg in (raw_server.get("args") or [])],
        env_masked={
            str(k): mask_secret(str(v))
            for k, v in env.items()
            if str(k).strip()
        },
        timeout_seconds=float(raw_server.get("timeout_seconds") or get_settings().mcp_tool_timeout_seconds),
        tools=tools,
        tool_count=len(tools),
        enabled_tool_count=enabled_tools,
        last_checked_at=raw_server.get("last_checked_at"),
        last_error=raw_server.get("last_error"),
        created_at=str(raw_server.get("created_at") or utc_now_iso()),
        updated_at=str(raw_server.get("updated_at") or utc_now_iso()),
    )
