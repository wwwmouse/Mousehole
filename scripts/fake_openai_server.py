"""极简零新依赖本地 Fake OpenAI HTTP 桩，供全栈 Playwright E2E 联调使用。

支持端点：
- GET  /health
- GET  /v1/models
- POST /v1/embeddings         返回确定性归一化向量
- POST /v1/chat/completions   第 1 轮流式返回 tool_calls 调用 save_artifact；
                              收到 role=tool 后流式返回带 [S1] 的终答与 usage。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

FAKE_MODEL = "fake-gpt-e2e"
FAKE_EMBED_MODEL = "fake-embed-e2e"


def _deterministic_vector(text: str, dims: int = 8) -> list[float]:
    digest = hashlib.sha256(text.encode("utf-8", errors="ignore")).digest()
    raw = [(digest[i] / 127.5) - 1.0 for i in range(dims)]
    norm = math.sqrt(sum(v * v for v in raw)) or 1.0
    return [round(v / norm, 6) for v in raw]


def _sse_chunk(payload: dict[str, Any]) -> bytes:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode()


class FakeOpenAIHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, body: dict[str, Any]) -> None:
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            return {}

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/health":
            self._send_json(200, {"ok": True})
            return
        if path.endswith("/models"):
            self._send_json(
                200,
                {
                    "object": "list",
                    "data": [
                        {"id": FAKE_MODEL, "object": "model", "owned_by": "fake"},
                    ],
                },
            )
            return
        self._send_json(404, {"error": f"unknown path: {path}"})

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        body = self._read_json()

        if path.endswith("/embeddings"):
            inp = body.get("input", [])
            texts = [inp] if isinstance(inp, str) else list(inp)
            data = [
                {
                    "object": "embedding",
                    "index": idx,
                    "embedding": _deterministic_vector(str(text)),
                }
                for idx, text in enumerate(texts)
            ]
            self._send_json(
                200,
                {
                    "object": "list",
                    "model": body.get("model") or FAKE_EMBED_MODEL,
                    "data": data,
                    "usage": {"prompt_tokens": len(texts) * 8, "total_tokens": len(texts) * 8},
                },
            )
            return

        if path.endswith("/chat/completions"):
            self._handle_chat(body)
            return

        self._send_json(404, {"error": f"unknown path: {path}"})

    def _send_sse_events(self, events: list[bytes]) -> None:
        raw = b"".join(events)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
        self.wfile.flush()

    def _handle_chat(self, body: dict[str, Any]) -> None:
        messages = body.get("messages") or []
        tools = body.get("tools") or []
        has_tool_result = any(m.get("role") == "tool" for m in messages if isinstance(m, dict))
        has_save_artifact = any(
            isinstance(t, dict) and (t.get("function") or {}).get("name") == "save_artifact"
            for t in tools
        )

        # 第 1 轮：流式触发 save_artifact 工具调用（含 [S1] 引用、KaTeX 公式与任务清单）。
        if has_save_artifact and not has_tool_result:
            args_payload = json.dumps(
                {
                    "title": "全栈联调成果",
                    "series_title": "全栈联调系列",
                    "content": (
                        "# 全栈联调成果\n\n"
                        "核心结论来自上传资料 [S1]。\n\n"
                        "关键公式：$E = mc^2$\n\n"
                        "- [x] 完成真实后端流式调用\n"
                        "- [ ] 人工核对导出文档\n"
                    ),
                },
                ensure_ascii=False,
            )
            mid = len(args_payload) // 2
            events = [
                _sse_chunk(
                    {
                        "id": "chatcmpl-fake-1",
                        "object": "chat.completion.chunk",
                        "model": FAKE_MODEL,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {
                                    "role": "assistant",
                                    "content": "正在整理资料并生成成果…",
                                },
                                "finish_reason": None,
                            }
                        ],
                    }
                ),
                _sse_chunk(
                    {
                        "id": "chatcmpl-fake-1",
                        "object": "chat.completion.chunk",
                        "model": FAKE_MODEL,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {
                                    "tool_calls": [
                                        {
                                            "index": 0,
                                            "id": "call_save_artifact_1",
                                            "type": "function",
                                            "function": {
                                                "name": "save_artifact",
                                                "arguments": args_payload[:mid],
                                            },
                                        }
                                    ]
                                },
                                "finish_reason": None,
                            }
                        ],
                    }
                ),
                _sse_chunk(
                    {
                        "id": "chatcmpl-fake-1",
                        "object": "chat.completion.chunk",
                        "model": FAKE_MODEL,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {
                                    "tool_calls": [
                                        {
                                            "index": 0,
                                            "function": {
                                                "arguments": args_payload[mid:],
                                            },
                                        }
                                    ]
                                },
                                "finish_reason": None,
                            }
                        ],
                    }
                ),
                _sse_chunk(
                    {
                        "id": "chatcmpl-fake-1",
                        "object": "chat.completion.chunk",
                        "model": FAKE_MODEL,
                        "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}],
                    }
                ),
                b"data: [DONE]\n\n",
            ]
            self._send_sse_events(events)
            return

        # 第 2 轮（或无工具请求）：流式返回带合法 [S1] 引用的终答与 usage。
        events = [
            _sse_chunk(
                {
                    "id": "chatcmpl-fake-2",
                    "object": "chat.completion.chunk",
                    "model": FAKE_MODEL,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"content": "已根据上传资料生成可溯源成果 [S1]，"},
                            "finish_reason": None,
                        }
                    ],
                }
            ),
            _sse_chunk(
                {
                    "id": "chatcmpl-fake-2",
                    "object": "chat.completion.chunk",
                    "model": FAKE_MODEL,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"content": "并在右侧检查器中保存。公式 $E = mc^2$ 已校验。"},
                            "finish_reason": None,
                        }
                    ],
                }
            ),
            _sse_chunk(
                {
                    "id": "chatcmpl-fake-2",
                    "object": "chat.completion.chunk",
                    "model": FAKE_MODEL,
                    "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 120, "completion_tokens": 48, "total_tokens": 168},
                }
            ),
            b"data: [DONE]\n\n",
        ]
        self._send_sse_events(events)


def main() -> int:
    parser = argparse.ArgumentParser(description="启动本地 Fake OpenAI 桩服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18089)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), FakeOpenAIHandler)
    print(f"Fake OpenAI server listening on http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
