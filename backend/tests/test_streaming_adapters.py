"""Offline httpx.MockTransport fixtures for unified streaming model adapters."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx

from app.modules.model import adapters


def _collect_events(coro_gen) -> list[dict[str, Any]]:
    async def _run() -> list[dict[str, Any]]:
        return [event async for event in coro_gen]

    return asyncio.run(_run())


def _patch_mock_client(monkeypatch, handler) -> None:
    def _get_client() -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(handler))

    monkeypatch.setattr(adapters, "get_http_client", _get_client)


def test_stream_openai_emits_text_parallel_tools_finish_and_usage(monkeypatch) -> None:
    captured_payloads: list[dict[str, Any]] = []
    sse_lines = [
        'data: {"choices":[{"delta":{"content":"正在查"}}]}',
        'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_a","function":{"name":"read_task_","arguments":"{\\"q\\":"}}]}}]}',
        'data: {"choices":[{"delta":{"tool_calls":[{"index":1,"id":"call_b","function":{"name":"save_artifact","arguments":"{\\"title\\":"}}]}}]}',
        'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"name":"files","arguments":"\\"abc\\"}"}}]}}]}',
        'data: {"choices":[{"delta":{"tool_calls":[{"index":1,"function":{"arguments":"\\"T\\"}"}}]}}]}',
        'data: {"choices":[{"delta":{},"finish_reason":"tool_calls"}]}',
        'data: {"choices":[],"usage":{"prompt_tokens":12,"completion_tokens":8,"total_tokens":20}}',
        "data: [DONE]",
    ]

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_payloads.append(json.loads(request.content.decode("utf-8")))
        body = ("\n\n".join(sse_lines) + "\n\n").encode("utf-8")
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=body,
        )

    _patch_mock_client(monkeypatch, _handler)
    tools = [{"type": "function", "function": {"name": "read_task_files", "parameters": {"type": "object"}}}]
    config = {"name": "custom", "kind": "openai", "api_key": "sk-test", "base_url": "https://example.invalid/v1"}

    events = _collect_events(
        adapters.stream(config, "gpt-test", [{"role": "user", "content": "hi"}], tools=tools)
    )

    assert captured_payloads[0]["tools"] == tools
    assert captured_payloads[0]["stream"] is True
    assert "thinking" not in captured_payloads[0]

    assert events[0] == {"type": "delta", "text": "正在查"}
    tool_deltas = [ev for ev in events if ev["type"] == "tool_call_delta"]
    assert len(tool_deltas) == 4
    assert {ev["index"] for ev in tool_deltas} == {0, 1}
    assert tool_deltas[0]["id"] == "call_a"
    assert tool_deltas[1]["id"] == "call_b"
    assert {"type": "finish", "reason": "tool_calls"} in events
    assert events[-1] == {
        "type": "usage",
        "usage": {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20},
    }


def test_stream_deepseek_reasoning_tools_and_thinking_disabled(monkeypatch) -> None:
    captured_payloads: list[dict[str, Any]] = []
    sse_lines = [
        'data: {"choices":[{"delta":{"reasoning_content":"先分析问题"}}]}',
        'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_ds","function":{"name":"read_task_files","arguments":"{}"}}]}}]}',
        'data: {"choices":[{"delta":{},"finish_reason":"tool_calls"}]}',
        "data: [DONE]",
    ]

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_payloads.append(json.loads(request.content.decode("utf-8")))
        body = ("\n\n".join(sse_lines) + "\n\n").encode("utf-8")
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=body,
        )

    _patch_mock_client(monkeypatch, _handler)
    config = {
        "name": "deepseek",
        "kind": "openai",
        "api_key": "sk-ds",
        "base_url": "https://api.deepseek.com/v1",
    }

    assert adapters.supports_reasoning_history(config) is True
    assert adapters.contains_tool_markup("normal text") is False
    assert adapters.contains_tool_markup("prefix <|DSML| invoke>") is True
    assert adapters.contains_tool_markup("<tool_call>{}</tool_call>") is True
    assert adapters.contains_tool_markup("｜｜DSML｜｜") is True

    events = _collect_events(
        adapters.stream(config, "deepseek-chat", [{"role": "user", "content": "hi"}], thinking=False)
    )

    assert captured_payloads[0]["thinking"] == {"type": "disabled"}
    assert events[0] == {"type": "reasoning", "text": "先分析问题"}
    assert events[1] == {
        "type": "tool_call_delta",
        "index": 0,
        "id": "call_ds",
        "name": "read_task_files",
        "arguments": "{}",
    }
    assert events[2] == {"type": "finish", "reason": "tool_calls"}


def test_stream_ollama_emits_thinking_content_dict_tools_and_usage(monkeypatch) -> None:
    captured_payloads: list[dict[str, Any]] = []
    ndjson_lines = [
        json.dumps({"message": {"thinking": "本地推理中"}}),
        json.dumps({"message": {"content": "我来看看"}}),
        json.dumps(
            {
                "message": {
                    "tool_calls": [
                        {
                            "function": {
                                "name": "read_task_file",
                                "arguments": {"filename": "notes.md"},
                            }
                        }
                    ]
                }
            }
        ),
        json.dumps(
            {
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 30,
                "eval_count": 14,
            }
        ),
    ]

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_payloads.append(json.loads(request.content.decode("utf-8")))
        body = ("\n".join(ndjson_lines) + "\n").encode("utf-8")
        return httpx.Response(
            200,
            headers={"content-type": "application/x-ndjson"},
            content=body,
        )

    _patch_mock_client(monkeypatch, _handler)
    tools = [{"type": "function", "function": {"name": "read_task_file", "parameters": {"type": "object"}}}]
    config = {"name": "ollama", "kind": "ollama", "base_url": "http://127.0.0.1:11434"}

    assert adapters.supports_reasoning_history(config) is False
    events = _collect_events(
        adapters.stream(config, "qwen3:8b", [{"role": "user", "content": "read"}], tools=tools)
    )

    assert captured_payloads[0]["tools"] == tools
    assert captured_payloads[0]["stream"] is True
    assert events[0] == {"type": "reasoning", "text": "本地推理中"}
    assert events[1] == {"type": "delta", "text": "我来看看"}
    assert events[2] == {
        "type": "tool_call_delta",
        "index": 0,
        "id": "call_0",
        "name": "read_task_file",
        "arguments": json.dumps({"filename": "notes.md"}, ensure_ascii=False),
    }
    assert events[3] == {"type": "finish", "reason": "stop"}
    assert events[4] == {
        "type": "usage",
        "usage": {"prompt_tokens": 30, "completion_tokens": 14, "total_tokens": 44},
    }
