"""Offline httpx.MockTransport fixtures for unified streaming model adapters."""

from __future__ import annotations

import asyncio
import copy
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


def test_stream_ollama_multi_chunk_tool_calls_use_monotonic_indices(monkeypatch) -> None:
    ndjson_lines = [
        json.dumps(
            {
                "message": {
                    "tool_calls": [
                        {
                            "function": {
                                "name": "read_task_file",
                                "arguments": {"filename": "a.md"},
                            }
                        }
                    ]
                }
            }
        ),
        json.dumps(
            {
                "message": {
                    "tool_calls": [
                        {
                            "function": {
                                "name": "save_artifact",
                                "arguments": {"title": "Summary"},
                            }
                        }
                    ]
                }
            }
        ),
        json.dumps({"done": True, "done_reason": "stop"}),
    ]

    def _handler(request: httpx.Request) -> httpx.Response:
        body = ("\n".join(ndjson_lines) + "\n").encode("utf-8")
        return httpx.Response(
            200,
            headers={"content-type": "application/x-ndjson"},
            content=body,
        )

    _patch_mock_client(monkeypatch, _handler)
    config = {"name": "ollama", "kind": "ollama", "base_url": "http://127.0.0.1:11434"}

    events = _collect_events(
        adapters.stream_ollama(config, "qwen3:8b", [{"role": "user", "content": "go"}])
    )

    tool_deltas = [ev for ev in events if ev["type"] == "tool_call_delta"]
    assert tool_deltas == [
        {
            "type": "tool_call_delta",
            "index": 0,
            "id": "call_0",
            "name": "read_task_file",
            "arguments": json.dumps({"filename": "a.md"}, ensure_ascii=False),
        },
        {
            "type": "tool_call_delta",
            "index": 1,
            "id": "call_1",
            "name": "save_artifact",
            "arguments": json.dumps({"title": "Summary"}, ensure_ascii=False),
        },
    ]


def test_ollama_stream_and_complete_normalize_string_tool_arguments_without_mutating(
    monkeypatch,
) -> None:
    captured_payloads: list[dict[str, Any]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        captured_payloads.append(payload)
        if payload.get("stream"):
            body = (json.dumps({"message": {"content": "ok"}, "done": True}) + "\n").encode(
                "utf-8"
            )
            return httpx.Response(
                200,
                headers={"content-type": "application/x-ndjson"},
                content=body,
            )
        return httpx.Response(
            200,
            json={"message": {"content": "ok"}, "prompt_eval_count": 5, "eval_count": 3},
        )

    _patch_mock_client(monkeypatch, _handler)
    config = {"name": "ollama", "kind": "ollama", "base_url": "http://127.0.0.1:11434"}
    messages: list[dict[str, Any]] = [
        {"role": "user", "content": "查一下资料"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_0",
                    "type": "function",
                    "function": {
                        "name": "read_task_file",
                        "arguments": '{"filename": "notes.md", "limit": 5}',
                    },
                },
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {
                        "name": "bad_json_tool",
                        "arguments": "{not-valid-json",
                    },
                },
                {
                    "id": "call_2",
                    "type": "function",
                    "function": {
                        "name": "non_object_json_tool",
                        "arguments": '["not", "a", "dict"]',
                    },
                },
                {
                    "id": "call_3",
                    "type": "function",
                    "function": {
                        "name": "already_dict_tool",
                        "arguments": {"existing": True},
                    },
                },
                {
                    "id": "call_4",
                    "type": "function",
                    "function": {
                        "name": "none_args_tool",
                        "arguments": None,
                    },
                },
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "call_0",
            "content": '{"ok": true}',
        },
    ]
    original_snapshot = copy.deepcopy(messages)

    stream_events = _collect_events(adapters.stream_ollama(config, "qwen3:8b", messages))
    complete_result = asyncio.run(adapters.complete_ollama(config, "qwen3:8b", messages))

    assert any(ev == {"type": "delta", "text": "ok"} for ev in stream_events)
    assert complete_result["content"] == "ok"
    assert len(captured_payloads) == 2

    for payload in captured_payloads:
        sent_messages = payload["messages"]
        assert sent_messages[0] == {"role": "user", "content": "查一下资料"}
        assert sent_messages[2] == {
            "role": "tool",
            "tool_call_id": "call_0",
            "content": '{"ok": true}',
        }
        sent_tool_calls = sent_messages[1]["tool_calls"]
        assert [tc["id"] for tc in sent_tool_calls] == [
            "call_0",
            "call_1",
            "call_2",
            "call_3",
            "call_4",
        ]
        assert sent_tool_calls[0]["function"]["arguments"] == {
            "filename": "notes.md",
            "limit": 5,
        }
        assert sent_tool_calls[1]["function"]["arguments"] == {}
        assert sent_tool_calls[2]["function"]["arguments"] == {}
        assert sent_tool_calls[3]["function"]["arguments"] == {"existing": True}
        assert sent_tool_calls[4]["function"]["arguments"] == {}

    assert messages == original_snapshot


def test_complete_openai_preserves_string_tool_arguments(monkeypatch) -> None:
    captured_payloads: list[dict[str, Any]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_payloads.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "done"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14},
            },
        )

    _patch_mock_client(monkeypatch, _handler)
    config = {
        "name": "deepseek",
        "kind": "openai",
        "base_url": "https://api.example.com/v1",
        "api_key": "sk-test-12345678",
    }
    raw_args = '{"filename": "notes.md"}'
    messages = [
        {"role": "user", "content": "查一下"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_0",
                    "type": "function",
                    "function": {"name": "read_task_file", "arguments": raw_args},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "call_0", "content": "ok"},
    ]

    result = asyncio.run(adapters.complete_openai(config, "deepseek-chat", messages))

    assert result["content"] == "done"
    assert len(captured_payloads) == 1
    sent_args = captured_payloads[0]["messages"][1]["tool_calls"][0]["function"]["arguments"]
    assert isinstance(sent_args, str)
    assert sent_args == raw_args
