# 模块职责：基于现有 httpx 与标准库 asyncio 的零依赖标准 MCP（2025-03-26）JSON-RPC 2.0 客户端。
# 支持传输：Streamable HTTP（JSON 与 SSE 响应、Mcp-Session-Id）与本地 stdio 子进程。
# 对外函数：
# - discover_tools(raw_server, *, timeout)：握手并分页调用 tools/list。
# - call_tool(raw_server, raw_tool_name, arguments, *, timeout, max_chars)：握手并调用 tools/call。
# - format_mcp_error(raw_server, exc)：把异常归一化为脱敏、可排查的中文错误信息。
from __future__ import annotations

import asyncio
import json
import os
from collections import deque
from typing import Any

import httpx

from app.core.logging import redact
from app.core.version import APP_VERSION
from app.modules.mcp.schemas import validate_mcp_http_url

MCP_PROTOCOL_VERSION = "2025-03-26"

CLIENT_INFO = {"name": "mousehole", "version": APP_VERSION}
MAX_LIST_PAGES = 20
MAX_MCP_RESPONSE_BYTES = 4 * 1024 * 1024
_STDERR_SNIPPET_LIMIT = 400
_STDERR_RING_MAX_BYTES = 4_096

# 仅透传子进程运行所需的最小系统环境变量，绝不把后端 DATABASE_URL / API Key 等敏感变量
# 泄漏给第三方 MCP stdio 子进程；用户显式配置的 server.env 会额外叠加。
_STDIO_SAFE_ENV_KEYS = frozenset(
    {
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "SYSTEMDRIVE",
        "WINDIR",
        "COMSPEC",
        "HOME",
        "USERPROFILE",
        "HOMEDRIVE",
        "HOMEPATH",
        "TMP",
        "TEMP",
        "TMPDIR",
        "APPDATA",
        "LOCALAPPDATA",
        "PROGRAMDATA",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "TERM",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "NODE_EXTRA_CA_CERTS",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "NO_PROXY",
        "PYTHONIOENCODING",
        "PYTHONUTF8",
        "VIRTUAL_ENV",
    }
)


def _build_stdio_env(extra_env: dict[str, Any] | None) -> dict[str, str]:
    """Construct a minimal, secret-free environment for stdio MCP subprocesses."""
    env: dict[str, str] = {
        key: value
        for key, value in os.environ.items()
        if key.upper() in _STDIO_SAFE_ENV_KEYS
    }
    for key, value in (extra_env or {}).items():
        cleaned_k = str(key).strip()
        if not cleaned_k:
            continue
        if os.name == "nt":
            for existing_k in [k for k in env if k.upper() == cleaned_k.upper()]:
                env.pop(existing_k, None)
        env[cleaned_k] = str(value)
    return env


class McpProtocolError(Exception):
    """Raised when an MCP server returns an invalid or error JSON-RPC response."""


McpError = McpProtocolError


def format_mcp_error(raw_server: dict[str, Any], exc: Exception) -> str:
    """Normalize any transport/protocol exception into a safe, actionable Chinese message."""
    name = str(raw_server.get("name") or raw_server.get("id") or "MCP 连接器")
    command = str(raw_server.get("command") or "").strip()

    if isinstance(exc, FileNotFoundError):
        cmd_label = command or "（未填写命令）"
        return (
            f"连接器「{name}」启动失败：找不到可执行命令「{cmd_label}」。"
            "请确认已在本机安装该命令；如在 Docker 容器中运行，请改用 Streamable HTTP 接入宿主机 MCP Server。"
        )
    if isinstance(exc, PermissionError):
        cmd_label = command or "（未填写命令）"
        return f"连接器「{name}」启动失败：无权执行命令「{cmd_label}」。"
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError, httpx.TimeoutException)):
        return f"连接器「{name}」请求超时，请检查服务是否正常运行或调大超时时间。"
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        snippet = redact(exc.response.text[:240].strip())
        if code in (401, 403):
            return f"连接器「{name}」鉴权失败（HTTP {code}），请检查 Headers 中的凭证配置。"
        suffix = f"：{snippet}" if snippet else ""
        return f"连接器「{name}」返回 HTTP {code}{suffix}"
    if isinstance(exc, httpx.HTTPError):
        detail = redact(str(exc)[:200].strip()) or exc.__class__.__name__
        return f"无法连接「{name}」（{detail}），请检查 URL、网络或服务状态。"
    if isinstance(exc, ValueError):
        return redact(str(exc)[:300])
    if isinstance(exc, McpProtocolError):
        return redact(str(exc)[:300])
    detail = redact(str(exc)[:200].strip())
    return (
        f"连接器「{name}」调用异常（{exc.__class__.__name__}"
        f"{'：' + detail if detail else ''}）"
    )


def _normalize_tool_annotations(raw: Any) -> dict[str, bool | None]:
    if not isinstance(raw, dict):
        return {
            "read_only": None,
            "destructive": None,
            "idempotent": None,
            "open_world": None,
        }

    def _opt_bool(*keys: str) -> bool | None:
        for key in keys:
            if key in raw and isinstance(raw[key], bool):
                return raw[key]
        return None

    return {
        "read_only": _opt_bool("readOnlyHint", "read_only"),
        "destructive": _opt_bool("destructiveHint", "destructive"),
        "idempotent": _opt_bool("idempotentHint", "idempotent"),
        "open_world": _opt_bool("openWorldHint", "open_world"),
    }


def _normalize_discovered_tool(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name") or "").strip()
    if not name:
        return None
    schema = raw.get("inputSchema")
    if not isinstance(schema, dict):
        schema = raw.get("input_schema") if isinstance(raw.get("input_schema"), dict) else {}
    return {
        "name": name,
        "description": str(raw.get("description") or "").strip(),
        "input_schema": schema,
        "annotations": _normalize_tool_annotations(raw.get("annotations")),
    }


def _parse_jsonrpc_error(err: Any) -> str:
    if isinstance(err, dict):
        code = err.get("code")
        msg = redact(str(err.get("message") or "未知错误"))
        return f"MCP 错误（{code}）：{msg}" if code is not None else f"MCP 错误：{msg}"
    return f"MCP 错误：{redact(str(err))}"


def _extract_result(message: dict[str, Any]) -> Any:
    if "error" in message and message["error"] is not None:
        raise McpProtocolError(_parse_jsonrpc_error(message["error"]))
    if "result" not in message:
        raise McpProtocolError("MCP 响应缺少 result 字段")
    return message["result"]


def _match_sse_payload(data_lines: list[str], request_id: int) -> dict[str, Any] | None:
    if not data_lines:
        return None
    payload = "\n".join(data_lines).strip()
    data_lines.clear()
    if not payload or payload == "[DONE]":
        return None
    try:
        obj = json.loads(payload)
    except json.JSONDecodeError:
        return None
    if isinstance(obj, dict) and obj.get("id") == request_id:
        return obj
    if isinstance(obj, list):
        for item in obj:
            if isinstance(item, dict) and item.get("id") == request_id:
                return item
    return None


def _parse_sse_for_id(raw_text: str, request_id: int) -> dict[str, Any] | None:
    """Parse SSE text and locate the JSON-RPC response matching request_id."""
    data_lines: list[str] = []
    for line in raw_text.splitlines():
        if line == "":
            found = _match_sse_payload(data_lines, request_id)
            if found is not None:
                return found
            continue
        if line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    return _match_sse_payload(data_lines, request_id)


class _StreamableHttpSession:
    def __init__(self, raw_server: dict[str, Any], timeout: float) -> None:
        url = validate_mcp_http_url(str(raw_server.get("url") or ""))
        self.url = url
        self.timeout = timeout
        self.base_headers: dict[str, str] = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "MCP-Protocol-Version": MCP_PROTOCOL_VERSION,
        }
        for key, value in (raw_server.get("headers") or {}).items():
            cleaned_k = str(key).strip()
            if cleaned_k:
                self.base_headers[cleaned_k] = str(value)
        self.session_id: str | None = None
        self.client: httpx.AsyncClient | None = None
        self._next_id = 0

    async def __aenter__(self) -> _StreamableHttpSession:
        self.client = httpx.AsyncClient(timeout=self.timeout)
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self.client is None:
            return
        try:
            if self.session_id:
                headers = dict(self.base_headers)
                headers["Mcp-Session-Id"] = self.session_id
                await self.client.delete(self.url, headers=headers)
        except Exception:  # noqa: BLE001 - best-effort remote session close
            pass
        finally:
            await self.client.aclose()
            self.client = None

    def _headers(self) -> dict[str, str]:
        headers = dict(self.base_headers)
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        return headers

    async def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        assert self.client is not None
        payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        resp = await self.client.post(self.url, headers=self._headers(), json=payload)
        if resp.status_code in (202, 204):
            return
        if resp.status_code >= 400:
            resp.raise_for_status()

    async def request(self, method: str, params: dict[str, Any] | None = None) -> Any:
        assert self.client is not None
        self._next_id += 1
        req_id = self._next_id
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            payload["params"] = params
        async with self.client.stream(
            "POST", self.url, headers=self._headers(), json=payload
        ) as resp:
            if resp.status_code >= 400:
                await resp.aread()
                resp.raise_for_status()
            new_sid = resp.headers.get("mcp-session-id")
            if new_sid:
                self.session_id = new_sid

            content_length = resp.headers.get("content-length")
            if content_length is not None:
                try:
                    if int(content_length) > MAX_MCP_RESPONSE_BYTES:
                        raise McpProtocolError(
                            f"MCP 响应体超过 {MAX_MCP_RESPONSE_BYTES // (1024 * 1024)} MB 上限"
                        )
                except ValueError:
                    pass

            content_type = (resp.headers.get("content-type") or "").lower()
            if "text/event-stream" in content_type:
                async def _read_sse_until_match() -> dict[str, Any] | None:
                    data_lines: list[str] = []
                    total_bytes = 0
                    async for line in resp.aiter_lines():
                        total_bytes += len(line.encode("utf-8")) + 1
                        if total_bytes > MAX_MCP_RESPONSE_BYTES:
                            raise McpProtocolError(
                                f"MCP SSE 响应流超过 {MAX_MCP_RESPONSE_BYTES // (1024 * 1024)} MB 上限"
                            )
                        if line == "":
                            found = _match_sse_payload(data_lines, req_id)
                            if found is not None:
                                return found
                            continue
                        if line.startswith("data:"):
                            data_lines.append(line[5:].lstrip())
                    return _match_sse_payload(data_lines, req_id)

                matched = await asyncio.wait_for(
                    _read_sse_until_match(), timeout=self.timeout
                )
                if matched is None:
                    raise McpProtocolError(f"SSE 响应中未找到请求 {req_id} 的返回消息")
                return _extract_result(matched)

            chunks: list[bytes] = []
            total_bytes = 0
            async for chunk in resp.aiter_bytes():
                total_bytes += len(chunk)
                if total_bytes > MAX_MCP_RESPONSE_BYTES:
                    raise McpProtocolError(
                        f"MCP 响应体超过 {MAX_MCP_RESPONSE_BYTES // (1024 * 1024)} MB 上限"
                    )
                chunks.append(chunk)
            raw_text = b"".join(chunks).decode("utf-8", errors="replace")
            if not raw_text.strip():
                raise McpProtocolError("MCP 服务返回了空响应")
            try:
                body = json.loads(raw_text)
            except json.JSONDecodeError as exc:
                raise McpProtocolError("MCP 服务返回了无法解析的 JSON 响应") from exc
            if isinstance(body, list):
                matched = next(
                    (
                        item
                        for item in body
                        if isinstance(item, dict) and item.get("id") == req_id
                    ),
                    None,
                )
                if matched is None:
                    raise McpProtocolError(f"批量 JSON-RPC 响应中未找到 id={req_id}")
                return _extract_result(matched)
            if not isinstance(body, dict):
                raise McpProtocolError("MCP JSON-RPC 响应格式不合法")
            return _extract_result(body)

    async def initialize(self) -> None:
        await self.request(
            "initialize",
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": CLIENT_INFO,
            },
        )
        await self.notify("notifications/initialized")


class _StdioSession:
    def __init__(self, raw_server: dict[str, Any], timeout: float) -> None:
        command = str(raw_server.get("command") or "").strip()
        if not command:
            raise ValueError("stdio 模式必须填写启动命令")
        self.command = command
        self.args = [str(arg) for arg in (raw_server.get("args") or [])]
        self.env = _build_stdio_env(raw_server.get("env"))
        self.timeout = timeout
        self.proc: asyncio.subprocess.Process | None = None
        self._stderr_chunks: deque[bytes] = deque()
        self._stderr_size = 0
        self._stderr_task: asyncio.Task[None] | None = None
        self._next_id = 0

    async def _drain_stderr(self) -> None:
        """Continuously drain stderr into a bounded tail buffer to prevent pipe deadlocks."""
        if self.proc is None or self.proc.stderr is None:
            return
        try:
            while True:
                chunk = await self.proc.stderr.read(1024)
                if not chunk:
                    break
                self._stderr_chunks.append(chunk)
                self._stderr_size += len(chunk)
                while self._stderr_size > _STDERR_RING_MAX_BYTES and self._stderr_chunks:
                    dropped = self._stderr_chunks.popleft()
                    self._stderr_size -= len(dropped)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - best-effort drain
            pass

    async def __aenter__(self) -> _StdioSession:
        self.proc = await asyncio.create_subprocess_exec(
            self.command,
            *self.args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=self.env,
            limit=MAX_MCP_RESPONSE_BYTES,
        )
        self._stderr_task = asyncio.create_task(self._drain_stderr())
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        proc = self.proc
        stderr_task = self._stderr_task
        self.proc = None
        self._stderr_task = None
        if proc is not None:
            try:
                if proc.stdin is not None and not proc.stdin.is_closing():
                    proc.stdin.close()
            except Exception:  # noqa: BLE001 - best-effort cleanup
                pass
            if proc.returncode is None:
                try:
                    await asyncio.wait_for(proc.wait(), timeout=0.5)
                except (TimeoutError, asyncio.TimeoutError):
                    try:
                        proc.terminate()
                        await asyncio.wait_for(proc.wait(), timeout=0.5)
                    except Exception:  # noqa: BLE001
                        try:
                            proc.kill()
                            await asyncio.wait_for(proc.wait(), timeout=0.5)
                        except Exception:  # noqa: BLE001
                            pass
        if stderr_task is not None:
            if not stderr_task.done():
                try:
                    await asyncio.wait_for(stderr_task, timeout=0.2)
                except (TimeoutError, asyncio.TimeoutError):
                    stderr_task.cancel()
                    await asyncio.gather(stderr_task, return_exceptions=True)
            else:
                await asyncio.gather(stderr_task, return_exceptions=True)

    async def _send_line(self, payload: dict[str, Any]) -> None:
        assert self.proc is not None and self.proc.stdin is not None
        encoded = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        self.proc.stdin.write(encoded)
        await self.proc.stdin.drain()

    async def _stderr_snippet(self) -> str:
        if self._stderr_task is not None and not self._stderr_task.done():
            await asyncio.wait({self._stderr_task}, timeout=0.15)
        if not self._stderr_chunks:
            return ""
        raw = b"".join(self._stderr_chunks)
        text = raw.decode("utf-8", errors="replace").strip()
        if len(text) > _STDERR_SNIPPET_LIMIT:
            text = text[-_STDERR_SNIPPET_LIMIT:]
        return redact(text)

    async def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        await self._send_line(payload)

    async def request(self, method: str, params: dict[str, Any] | None = None) -> Any:
        assert self.proc is not None and self.proc.stdout is not None
        self._next_id += 1
        req_id = self._next_id
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            payload["params"] = params
        await self._send_line(payload)

        async def _read_until_match() -> dict[str, Any]:
            assert self.proc is not None and self.proc.stdout is not None
            while True:
                line = await self.proc.stdout.readline()
                if not line:
                    err = await self._stderr_snippet()
                    code = self.proc.returncode
                    suffix = f"：{err}" if err else ""
                    raise McpProtocolError(
                        f"stdio 子进程提前退出（exit={code}）{suffix}"
                    )
                text = line.decode("utf-8", errors="replace").strip()
                if not text:
                    continue
                try:
                    msg = json.loads(text)
                except json.JSONDecodeError:
                    # Some servers emit non-JSON banner lines before replying; skip them.
                    continue
                if isinstance(msg, dict) and msg.get("id") == req_id:
                    return msg

        matched = await asyncio.wait_for(_read_until_match(), timeout=self.timeout)
        return _extract_result(matched)

    async def initialize(self) -> None:
        await self.request(
            "initialize",
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": CLIENT_INFO,
            },
        )
        await self.notify("notifications/initialized")


def _open_session(raw_server: dict[str, Any], timeout: float):
    if raw_server.get("transport") == "stdio":
        return _StdioSession(raw_server, timeout)
    return _StreamableHttpSession(raw_server, timeout)


def _format_tool_content(content: Any) -> str:
    if not isinstance(content, list):
        if content is None:
            return ""
        return str(content)
    parts: list[str] = []
    for block in content:
        if not isinstance(block, dict):
            parts.append(str(block))
            continue
        block_type = block.get("type")
        if block_type == "text":
            parts.append(str(block.get("text") or ""))
        elif block_type == "image":
            mime = block.get("mimeType") or "image"
            parts.append(f"[图片内容：{mime}]")
        elif block_type == "audio":
            mime = block.get("mimeType") or "audio"
            parts.append(f"[音频内容：{mime}]")
        elif block_type == "resource":
            res = block.get("resource") if isinstance(block.get("resource"), dict) else {}
            if "text" in res and res["text"] is not None:
                parts.append(str(res["text"]))
            else:
                uri = res.get("uri") or "resource"
                parts.append(f"[资源：{uri}]")
        else:
            parts.append(f"[{block_type or 'unknown'} 内容]")
    return "\n".join(part for part in parts if part)


async def discover_tools(raw_server: dict[str, Any], *, timeout: float) -> list[dict[str, Any]]:
    """Connect to an MCP server, initialize, paginate tools/list, and normalize tool specs."""
    async with _open_session(raw_server, timeout) as session:
        await session.initialize()
        tools: list[dict[str, Any]] = []
        cursor: str | None = None
        for _ in range(MAX_LIST_PAGES):
            params = {"cursor": cursor} if cursor else {}
            result = await session.request("tools/list", params)
            if not isinstance(result, dict):
                raise McpProtocolError("tools/list 响应格式不合法")
            raw_tools = result.get("tools") or []
            if not isinstance(raw_tools, list):
                raise McpProtocolError("tools/list 返回的 tools 字段不是数组")
            for item in raw_tools:
                normalized = _normalize_discovered_tool(item)
                if normalized is not None:
                    tools.append(normalized)
            next_cursor = result.get("nextCursor")
            if isinstance(next_cursor, str) and next_cursor:
                cursor = next_cursor
            else:
                break
        return tools


async def call_tool(
    raw_server: dict[str, Any],
    raw_tool_name: str,
    arguments: dict[str, Any],
    *,
    timeout: float,
    max_chars: int,
) -> dict[str, Any]:
    """Connect to an MCP server, initialize, invoke tools/call, and truncate safely."""
    async with _open_session(raw_server, timeout) as session:
        await session.initialize()
        result = await session.request(
            "tools/call",
            {
                "name": raw_tool_name,
                "arguments": arguments if isinstance(arguments, dict) else {},
            },
        )
        if not isinstance(result, dict):
            raise McpProtocolError("tools/call 响应格式不合法")

        is_error = bool(result.get("isError", False))
        text = _format_tool_content(result.get("content"))
        if not text and result.get("structuredContent") is not None:
            text = json.dumps(result["structuredContent"], ensure_ascii=False, indent=2)

        truncated = False
        original_len = len(text)
        if max_chars > 0 and original_len > max_chars:
            text = (
                text[:max_chars]
                + f"\n…（已截断：原始共 {original_len} 字符，仅保留前 {max_chars} 字符）"
            )
            truncated = True

        if is_error:
            summary = f"工具执行返回错误（{text[:80] if text else '无详细信息'}）"
        elif not text:
            summary = "已执行（无返回文本）"
        elif truncated:
            summary = f"已执行，返回 {original_len} 字符（已截断至 {max_chars} 字符）"
        else:
            summary = f"已执行，返回 {original_len} 字符"

        return {
            "ok": not is_error,
            "summary": summary,
            "content": text,
            "is_error": is_error,
            "truncated": truncated,
        }
