# 模块职责：Provider 适配器：OpenAI 兼容与 Ollama 的流式/非流式调用。
# 输出契约：流式产出 {type: delta|reasoning|tool_call_delta|finish|usage}，失败显式抛 ProviderError。

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.shared.exceptions import ProviderError, ProviderNotConfiguredError
from app.shared.usage import normalize_usage

DEFAULT_TIMEOUT = httpx.Timeout(120.0, connect=10.0)
_DEFAULT_LIMITS = httpx.Limits(max_connections=20, max_keepalive_connections=10)

_shared_client: httpx.AsyncClient | None = None
_shared_client_loop: asyncio.AbstractEventLoop | None = None


def get_http_client() -> httpx.AsyncClient:
    """Return a shared httpx.AsyncClient bound to the current running event loop."""
    global _shared_client, _shared_client_loop
    loop = asyncio.get_running_loop()
    if (
        _shared_client is not None
        and not _shared_client.is_closed
        and _shared_client_loop is loop
    ):
        return _shared_client
    _shared_client = httpx.AsyncClient(
        timeout=DEFAULT_TIMEOUT, limits=_DEFAULT_LIMITS
    )
    _shared_client_loop = loop
    return _shared_client


async def aclose_http_client() -> None:
    """Close and reset the shared model HTTP connection pool (called on app shutdown)."""
    global _shared_client, _shared_client_loop
    client = _shared_client
    loop = _shared_client_loop
    _shared_client = None
    _shared_client_loop = None
    if client is None or client.is_closed:
        return
    if loop is not None and loop.is_closed():
        return
    await client.aclose()


def _snippet(raw: bytes, limit: int = 300) -> str:
    text = raw.decode("utf-8", errors="replace").strip()
    return text[:limit]


_TOOL_MARKUP_MARKERS = ("<|DSML|", "<tool_call", "</tool_call>", "｜｜DSML｜｜")


def supports_reasoning_history(config: dict[str, Any] | None) -> bool:
    """Return True if the provider uses reasoning_content history / thinking toggle."""
    if not config:
        return False
    name = str(config.get("name") or "").casefold()
    base_url = str(config.get("base_url") or "").casefold()
    return name == "deepseek" or "deepseek" in base_url


def contains_tool_markup(text: str) -> bool:
    """Detect raw provider-specific tool markup leaked into assistant text."""
    return any(marker in text for marker in _TOOL_MARKUP_MARKERS)


def _normalize_ollama_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return a non-mutating copy of messages with Ollama-compatible dict tool arguments."""
    normalized: list[dict[str, Any]] = []
    for msg in messages:
        if msg.get("role") != "assistant" or not isinstance(msg.get("tool_calls"), list):
            normalized.append(dict(msg))
            continue
        new_tool_calls: list[Any] = []
        for tc in msg["tool_calls"]:
            if not isinstance(tc, dict):
                new_tool_calls.append(tc)
                continue
            fn = tc.get("function")
            if not isinstance(fn, dict):
                new_tool_calls.append(dict(tc))
                continue
            args = fn.get("arguments")
            if isinstance(args, dict):
                normalized_args: dict[str, Any] = dict(args)
            elif isinstance(args, str):
                try:
                    parsed = json.loads(args)
                except (json.JSONDecodeError, TypeError):
                    parsed = {}
                normalized_args = parsed if isinstance(parsed, dict) else {}
            else:
                normalized_args = {}
            new_tool_calls.append(
                {**tc, "function": {**fn, "arguments": normalized_args}}
            )
        normalized.append({**msg, "tool_calls": new_tool_calls})
    return normalized


async def stream_openai(
    config: dict[str, Any],
    model: str,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    thinking: bool | None = None,
) -> AsyncIterator[dict[str, Any]]:
    api_key = (config.get("api_key") or "").strip()
    if not api_key and config.get("is_builtin", True):
        raise ProviderNotConfiguredError(
            f"Provider {config['name']} 尚未配置 API Key",
            details={"provider": config["name"]},
        )
    url = config["base_url"].rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if tools:
        payload["tools"] = tools
    if temperature is not None:
        payload["temperature"] = temperature
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    if thinking is False and supports_reasoning_history(config):
        payload["thinking"] = {"type": "disabled"}
    usage: dict[str, int] | None = None
    try:
        client = get_http_client()
        async with client.stream(
            "POST", url, headers=headers, json=payload
        ) as response:
            if response.status_code >= 400:
                body = await response.aread()
                raise ProviderError(
                    f"模型服务返回错误（HTTP {response.status_code}）",
                    transient=response.status_code >= 500,
                    details={"provider": config["name"], "body": _snippet(body)},
                )
            async for line in response.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    event = json.loads(data)
                except json.JSONDecodeError:
                    continue
                choices = event.get("choices") or []
                if choices:
                    delta = choices[0].get("delta") or {}
                    reasoning = delta.get("reasoning_content")
                    if reasoning:
                        yield {"type": "reasoning", "text": reasoning}
                    text = delta.get("content")
                    if text:
                        yield {"type": "delta", "text": text}
                    for tc in delta.get("tool_calls") or []:
                        fn = tc.get("function") or {}
                        yield {
                            "type": "tool_call_delta",
                            "index": int(tc.get("index", 0)),
                            "id": tc.get("id"),
                            "name": fn.get("name"),
                            "arguments": fn.get("arguments"),
                        }
                    finish_reason = choices[0].get("finish_reason")
                    if finish_reason:
                        yield {"type": "finish", "reason": finish_reason}
                if event.get("usage"):
                    usage = normalize_usage(event["usage"])
    except httpx.HTTPError as exc:
        raise ProviderError(
            f"无法连接模型服务：{exc.__class__.__name__}",
            transient=True,
            details={"provider": config["name"], "base_url": config["base_url"]},
        ) from exc
    if usage:
        yield {"type": "usage", "usage": usage}


async def stream_ollama(
    config: dict[str, Any],
    model: str,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    thinking: bool | None = None,
) -> AsyncIterator[dict[str, Any]]:
    url = config["base_url"].rstrip("/") + "/api/chat"
    options: dict[str, Any] = {}
    if temperature is not None:
        options["temperature"] = temperature
    if max_tokens is not None:
        options["num_predict"] = max_tokens
    payload: dict[str, Any] = {
        "model": model,
        "messages": _normalize_ollama_messages(messages),
        "stream": True,
    }
    if tools:
        payload["tools"] = tools
    if options:
        payload["options"] = options
    _ = thinking
    try:
        client = get_http_client()
        async with client.stream("POST", url, json=payload) as response:
            if response.status_code >= 400:
                body = await response.aread()
                raise ProviderError(
                    f"Ollama 返回错误（HTTP {response.status_code}）",
                    transient=response.status_code >= 500,
                    details={"provider": "ollama", "body": _snippet(body)},
                )
            tool_call_index = 0
            async for line in response.aiter_lines():
                if not line.strip():
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                message = event.get("message") or {}
                reasoning = message.get("thinking")
                if reasoning:
                    yield {"type": "reasoning", "text": reasoning}
                text = message.get("content")
                if text:
                    yield {"type": "delta", "text": text}
                for tc in message.get("tool_calls") or []:
                    fn = tc.get("function") or {}
                    arguments = fn.get("arguments")
                    if arguments is not None and not isinstance(arguments, str):
                        arguments = json.dumps(arguments, ensure_ascii=False)
                    yield {
                        "type": "tool_call_delta",
                        "index": tool_call_index,
                        "id": tc.get("id") or f"call_{tool_call_index}",
                        "name": fn.get("name"),
                        "arguments": arguments,
                    }
                    tool_call_index += 1
                if event.get("done"):
                    yield {
                        "type": "finish",
                        "reason": event.get("done_reason") or "stop",
                    }
                    usage = normalize_usage(
                        {
                            "prompt_tokens": event.get("prompt_eval_count"),
                            "completion_tokens": event.get("eval_count"),
                        }
                    )
                    if usage:
                        yield {"type": "usage", "usage": usage}
                    break
    except httpx.HTTPError as exc:
        raise ProviderError(
            f"无法连接 Ollama：{exc.__class__.__name__}",
            transient=True,
            details={"provider": "ollama", "base_url": config["base_url"]},
        ) from exc


async def complete_openai(
    config: dict[str, Any],
    model: str,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    thinking: bool | None = None,
) -> dict[str, Any]:
    api_key = (config.get("api_key") or "").strip()
    if not api_key and config.get("is_builtin", True):
        raise ProviderNotConfiguredError(
            f"Provider {config['name']} 尚未配置 API Key",
            details={"provider": config["name"]},
        )
    url = config["base_url"].rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload: dict[str, Any] = {"model": model, "messages": messages, "stream": False}
    if tools:
        payload["tools"] = tools
    if temperature is not None:
        payload["temperature"] = temperature
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    # Providers with reasoning_content history requirements: when tools are used,
    # callers that cannot supply full reasoning history can disable thinking explicitly.
    if thinking is False and supports_reasoning_history(config):
        payload["thinking"] = {"type": "disabled"}
    try:
        client = get_http_client()
        response = await client.post(
            url,
            headers=headers,
            json=payload,
        )
        if response.status_code >= 400:
            raise ProviderError(
                f"模型服务返回错误（HTTP {response.status_code}）",
                transient=response.status_code >= 500,
                details={"provider": config["name"], "body": _snippet(response.content)},
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderError(
                "模型服务返回了无法解析的 JSON 响应",
                details={"provider": config["name"], "body": _snippet(response.content)},
            ) from exc
        if not isinstance(data, dict):
            raise ProviderError(
                "模型服务返回了非预期的响应格式",
                details={"provider": config["name"]},
            )
    except httpx.HTTPError as exc:
        raise ProviderError(
            f"无法连接模型服务：{exc.__class__.__name__}",
            transient=True,
            details={"provider": config["name"], "base_url": config["base_url"]},
        ) from exc

    choice = (data.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    tool_calls = []
    for index, call in enumerate(message.get("tool_calls") or []):
        function = call.get("function") or {}
        tool_calls.append(
            {
                "id": call.get("id") or f"call_{index}",
                "name": function.get("name", ""),
                "arguments": function.get("arguments") or "{}",
            }
        )
    return {
        "content": message.get("content") or "",
        "reasoning_content": message.get("reasoning_content"),
        "tool_calls": tool_calls,
        "usage": normalize_usage(data.get("usage")),
    }


async def complete_ollama(
    config: dict[str, Any],
    model: str,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> dict[str, Any]:
    url = config["base_url"].rstrip("/") + "/api/chat"
    options: dict[str, Any] = {}
    if temperature is not None:
        options["temperature"] = temperature
    if max_tokens is not None:
        options["num_predict"] = max_tokens
    payload: dict[str, Any] = {
        "model": model,
        "messages": _normalize_ollama_messages(messages),
        "stream": False,
    }
    if options:
        payload["options"] = options
    if tools:
        payload["tools"] = tools
    try:
        client = get_http_client()
        response = await client.post(url, json=payload)
        if response.status_code >= 400:
            raise ProviderError(
                f"Ollama 返回错误（HTTP {response.status_code}）",
                transient=response.status_code >= 500,
                details={"provider": "ollama", "body": _snippet(response.content)},
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderError(
                "Ollama 返回了无法解析的 JSON 响应",
                details={"provider": "ollama", "body": _snippet(response.content)},
            ) from exc
        if not isinstance(data, dict):
            raise ProviderError(
                "Ollama 返回了非预期的响应格式",
                details={"provider": "ollama"},
            )
    except httpx.HTTPError as exc:
        raise ProviderError(
            f"无法连接 Ollama：{exc.__class__.__name__}",
            transient=True,
            details={"provider": "ollama", "base_url": config["base_url"]},
        ) from exc

    message = data.get("message") or {}
    tool_calls = []
    for index, call in enumerate(message.get("tool_calls") or []):
        function = call.get("function") or {}
        arguments = function.get("arguments")
        if not isinstance(arguments, str):
            arguments = json.dumps(arguments or {}, ensure_ascii=False)
        tool_calls.append(
            {
                "id": f"call_{index}",
                "name": function.get("name", ""),
                "arguments": arguments,
            }
        )
    return {
        "content": message.get("content") or "",
        "tool_calls": tool_calls,
        "usage": normalize_usage(
            {
                "prompt_tokens": data.get("prompt_eval_count"),
                "completion_tokens": data.get("eval_count"),
            }
        ),
    }


async def complete(
    config: dict[str, Any],
    model: str,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    thinking: bool | None = None,
) -> dict[str, Any]:
    kind = config.get("kind")
    if kind == "openai":
        return await complete_openai(
            config,
            model,
            messages,
            tools=tools,
            temperature=temperature,
            max_tokens=max_tokens,
            thinking=thinking,
        )
    if kind == "ollama":
        return await complete_ollama(
            config,
            model,
            messages,
            tools=tools,
            temperature=temperature,
            max_tokens=max_tokens,
        )
    raise ProviderError(
        f"不支持的 Provider 类型：{kind}", details={"provider": config.get("name")}
    )


async def stream(
    config: dict[str, Any],
    model: str,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    thinking: bool | None = None,
) -> AsyncIterator[dict[str, Any]]:
    kind = config.get("kind")
    if kind == "openai":
        async for event in stream_openai(
            config,
            model,
            messages,
            tools=tools,
            temperature=temperature,
            max_tokens=max_tokens,
            thinking=thinking,
        ):
            yield event
    elif kind == "ollama":
        async for event in stream_ollama(
            config,
            model,
            messages,
            tools=tools,
            temperature=temperature,
            max_tokens=max_tokens,
            thinking=thinking,
        ):
            yield event
    else:
        raise ProviderError(
            f"不支持的 Provider 类型：{kind}", details={"provider": config.get("name")}
        )
