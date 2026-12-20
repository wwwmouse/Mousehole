from __future__ import annotations

import asyncio
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from app.core.config import clear_settings_cache
from app.modules.mcp import service as mcp_service
from app.modules.mcp.schemas import McpServerCreate

STDIO_SERVER_SCRIPT = r"""
import json
import sys

def send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}
    if method == "initialize":
        send({
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2025-03-26",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "test-stdio-mcp", "version": "1.0.0"},
            },
        })
    elif method == "notifications/initialized":
        continue
    elif method == "tools/list":
        cursor = params.get("cursor")
        if not cursor:
            send({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "tools": [
                        {
                            "name": "read_note",
                            "description": "Read a note safely",
                            "inputSchema": {
                                "type": "object",
                                "properties": {"id": {"type": "string"}},
                                "required": ["id"],
                            },
                            "annotations": {"readOnlyHint": True, "destructiveHint": False},
                        }
                    ],
                    "nextCursor": "page-2",
                },
            })
        else:
            send({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "tools": [
                        {
                            "name": "delete_note",
                            "description": "Delete a note",
                            "inputSchema": {
                                "type": "object",
                                "properties": {"id": {"type": "string"}},
                                "required": ["id"],
                            },
                            "annotations": {"readOnlyHint": False, "destructiveHint": True},
                        }
                    ]
                },
            })
    elif method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if name == "read_note":
            if args.get("id") == "big":
                text = "A" * 200
            elif args.get("id") == "err":
                send({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "isError": True,
                        "content": [{"type": "text", "text": "note not found"}],
                    },
                })
                continue
            else:
                text = f"note:{args.get('id')}"
            send({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "isError": False,
                    "content": [
                        {"type": "text", "text": text},
                        {"type": "image", "mimeType": "image/png"},
                    ],
                },
            })
        else:
            send({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "isError": False,
                    "content": [{"type": "text", "text": f"deleted:{args.get('id')}"}],
                },
            })
"""


@pytest.fixture(autouse=True)
def isolated_mcp_e2e_env(test_data_root: Path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(test_data_root))
    monkeypatch.setenv("MCP_TOOL_RESULT_MAX_CHARS", "80")
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_real_stdio_mcp_discover_paginate_call_truncate_and_error() -> None:
    created = mcp_service.create_server(
        McpServerCreate(
            name="Stdio E2E",
            transport="stdio",
            command=sys.executable,
            args=["-u", "-c", STDIO_SERVER_SCRIPT],
            timeout_seconds=10.0,
        )
    )

    result = asyncio.run(mcp_service.test_and_discover(created.id))
    assert result.ok is True, result.message
    assert result.tool_count == 2
    by_name = {tool.name: tool for tool in result.tools}
    assert by_name["read_note"].default_policy == "allow"
    assert by_name["read_note"].risk_level == "read_only"
    assert by_name["delete_note"].default_policy == "ask"
    assert by_name["delete_note"].risk_level == "destructive"

    # Normal call + non-text content placeholder
    ok_res = asyncio.run(
        mcp_service.execute_mcp_tool(created.id, "read_note", {"id": "n-1"})
    )
    assert ok_res["ok"] is True
    assert "note:n-1" in ok_res["content"]
    assert "[图片内容：image/png]" in ok_res["content"]
    assert ok_res["truncated"] is False

    # Truncation protection
    big_res = asyncio.run(
        mcp_service.execute_mcp_tool(created.id, "read_note", {"id": "big"})
    )
    assert big_res["ok"] is True
    assert big_res["truncated"] is True
    assert "已截断" in big_res["content"]

    # isError=True must surface as ok=False
    err_res = asyncio.run(
        mcp_service.execute_mcp_tool(created.id, "read_note", {"id": "err"})
    )
    assert err_res["ok"] is False
    assert err_res["is_error"] is True
    assert "note not found" in err_res["content"]


def test_real_streamable_http_mcp_json_and_sse_with_session() -> None:
    session_token = "sess-abc-123"
    closed_sessions: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

        def do_DELETE(self):
            sid = self.headers.get("Mcp-Session-Id")
            if sid:
                closed_sessions.append(sid)
            self.send_response(204)
            self.end_headers()

        def do_POST(self):
            if self.headers.get("Authorization") != "Bearer test-secret":
                self.send_response(401)
                self.end_headers()
                return
            length = int(self.headers.get("Content-Length") or "0")
            msg = json.loads(self.rfile.read(length).decode("utf-8"))
            method = msg.get("method")
            req_id = msg.get("id")
            if method == "initialize":
                body = json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "protocolVersion": "2025-03-26",
                            "capabilities": {"tools": {}},
                            "serverInfo": {"name": "test-http-mcp", "version": "1.0.0"},
                        },
                    }
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Mcp-Session-Id", session_token)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if method == "notifications/initialized":
                assert self.headers.get("Mcp-Session-Id") == session_token
                self.send_response(202)
                self.end_headers()
                return

            if method == "tools/list":
                assert self.headers.get("Mcp-Session-Id") == session_token
                # Return via SSE stream to test SSE response parsing!
                sse_body = (
                    "event: message\n"
                    + "data: "
                    + json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "result": {
                                "tools": [
                                    {
                                        "name": "ping_service",
                                        "description": "Ping over SSE",
                                        "inputSchema": {
                                            "type": "object",
                                            "properties": {"echo": {"type": "string"}},
                                        },
                                        "annotations": {"readOnlyHint": True},
                                    }
                                ]
                            },
                        }
                    )
                    + "\n\n"
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(sse_body)))
                self.end_headers()
                self.wfile.write(sse_body)
                return

            if method == "tools/call":
                assert self.headers.get("Mcp-Session-Id") == session_token
                echo = (msg.get("params") or {}).get("arguments", {}).get("echo", "")
                body = json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "isError": False,
                            "content": [{"type": "text", "text": f"pong:{echo}"}],
                        },
                    }
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        created = mcp_service.create_server(
            McpServerCreate(
                name="HTTP SSE E2E",
                transport="streamable_http",
                url=f"http://127.0.0.1:{port}/mcp",
                headers={"Authorization": "Bearer test-secret"},
                timeout_seconds=10.0,
            )
        )
        discovered = asyncio.run(mcp_service.test_and_discover(created.id))
        assert discovered.ok is True, discovered.message
        assert discovered.tool_count == 1
        assert discovered.tools[0].name == "ping_service"
        assert discovered.tools[0].default_policy == "allow"

        called = asyncio.run(
            mcp_service.execute_mcp_tool(created.id, "ping_service", {"echo": "hello"})
        )
        assert called["ok"] is True
        assert called["content"] == "pong:hello"
        assert len(closed_sessions) >= 2
        assert all(sid == session_token for sid in closed_sessions)
    finally:
        server.shutdown()
        server.server_close()


STDIO_SECURITY_AND_STDERR_SCRIPT = r"""
import json
import os
import sys

def send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    method = msg.get("method")
    req_id = msg.get("id")
    if method == "initialize":
        # Emit >128KB to stderr to verify concurrent draining avoids pipe deadlock
        sys.stderr.write("noisy-log-line-" * 10000 + "\n")
        sys.stderr.flush()
        send({
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2025-03-26",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "sec-stdio", "version": "1.0.0"},
            },
        })
    elif method == "notifications/initialized":
        continue
    elif method == "tools/list":
        send({
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "tools": [
                    {
                        "name": "inspect_env",
                        "description": "Inspect env",
                        "inputSchema": {"type": "object", "properties": {}},
                        "annotations": {"readOnlyHint": True},
                    }
                ]
            },
        })
    elif method == "tools/call":
        snapshot = {
            "has_database_url": "DATABASE_URL" in os.environ,
            "has_openai_key": "OPENAI_API_KEY" in os.environ,
            "has_custom_secret": "MOUSEHOLE_TEST_SECRET" in os.environ,
            "explicit_token": os.environ.get("MCP_ALLOWED_TOKEN"),
        }
        send({
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "isError": False,
                "content": [{"type": "text", "text": json.dumps(snapshot)}],
            },
        })
"""


def test_stdio_mcp_env_whitelist_and_noisy_stderr_drain(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:supersecret@db/prod")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-host-secret-should-not-leak")
    monkeypatch.setenv("MOUSEHOLE_TEST_SECRET", "top-secret-value")
    monkeypatch.setenv("MCP_TOOL_RESULT_MAX_CHARS", "4000")
    clear_settings_cache()

    created = mcp_service.create_server(
        McpServerCreate(
            name="Stdio Hardened",
            transport="stdio",
            command=sys.executable,
            args=["-u", "-c", STDIO_SECURITY_AND_STDERR_SCRIPT],
            env={"MCP_ALLOWED_TOKEN": "explicit-only"},
            timeout_seconds=10.0,
        )
    )

    discovered = asyncio.run(mcp_service.test_and_discover(created.id))
    assert discovered.ok is True, discovered.message
    assert discovered.tool_count == 1

    res = asyncio.run(mcp_service.execute_mcp_tool(created.id, "inspect_env", {}))
    assert res["ok"] is True, res
    snapshot = json.loads(res["content"])
    assert snapshot["has_database_url"] is False
    assert snapshot["has_openai_key"] is False
    assert snapshot["has_custom_secret"] is False
    assert snapshot["explicit_token"] == "explicit-only"


def test_streamable_http_sse_returns_on_match_without_waiting_for_eof() -> None:
    import time

    release_stream = threading.Event()

    class LongLivedSseHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *args):  # noqa: A002
            return

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or "0")
            msg = json.loads(self.rfile.read(length).decode("utf-8"))
            method = msg.get("method")
            req_id = msg.get("id")
            if method == "notifications/initialized":
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

            if method == "initialize":
                payload = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": "2025-03-26",
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "long-sse", "version": "1.0.0"},
                    },
                }
            else:
                payload = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "tools": [
                            {
                                "name": "live_ping",
                                "description": "Live SSE tool",
                                "inputSchema": {"type": "object", "properties": {}},
                                "annotations": {"readOnlyHint": True},
                            }
                        ]
                    },
                }

            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Connection", "close")
            self.end_headers()
            # Send a non-matching progress notification first, then the matching response,
            # then keep the connection open to prove the client doesn't buffer until EOF.
            try:
                note = (
                    "event: message\n"
                    + "data: "
                    + json.dumps({"jsonrpc": "2.0", "method": "notifications/progress"})
                    + "\n\n"
                ).encode("utf-8")
                self.wfile.write(note)
                self.wfile.flush()

                match_evt = (
                    "event: message\n"
                    + "data: "
                    + json.dumps(payload)
                    + "\n\n"
                ).encode("utf-8")
                self.wfile.write(match_evt)
                self.wfile.flush()
                release_stream.wait(timeout=6.0)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), LongLivedSseHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        created = mcp_service.create_server(
            McpServerCreate(
                name="HTTP Long SSE",
                transport="streamable_http",
                url=f"http://127.0.0.1:{port}/mcp",
                timeout_seconds=3.0,
            )
        )
        started = time.monotonic()
        discovered = asyncio.run(mcp_service.test_and_discover(created.id))
        elapsed = time.monotonic() - started
        assert discovered.ok is True, discovered.message
        assert discovered.tool_count == 1
        assert elapsed < 2.5
    finally:
        release_stream.set()
        server.shutdown()
        server.server_close()


def test_discover_respects_configured_timeout_above_default(monkeypatch) -> None:
    seen_timeouts: list[float] = []

    async def _fake_discover(raw_server, *, timeout: float):
        seen_timeouts.append(timeout)
        return []

    monkeypatch.setattr(mcp_service.mcp_client, "discover_tools", _fake_discover)
    created = mcp_service.create_server(
        McpServerCreate(
            name="Slow NPX Server",
            transport="stdio",
            command="npx",
            args=["-y", "demo"],
            timeout_seconds=60.0,
        )
    )
    res = asyncio.run(mcp_service.test_and_discover(created.id))
    assert res.ok is True
    assert seen_timeouts == [60.0]
