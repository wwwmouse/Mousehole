# 模块职责：编排 Chat 的单循环流式对话：准备上下文、流式工具调用、审批挂起、终答与消息落库。
# 对外函数：
# - prepare_chat_turn(session, task_id, payload)：请求开始前完成同步准备并写入 user message。
# - run_chat_turn(plan, factory)：产出 start/thinking/delta/tool_call/tool_result/done/error 结构化事件。
# 对外类型：
# - ChatTurnEvent：API 层将其转换为 SSE 帧。
# - ChatTurnPlan：一轮对话已准备好的不可变输入。
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.modules.artifact import service as artifact_service
from app.modules.context.builder import estimate_tokens
from app.modules.conversation import service as conversation_service
from app.modules.conversation import tools as chat_tools
from app.modules.conversation.approvals import approval_manager, sanitize_arguments
from app.modules.conversation.chat_context import (
    CHAT_FILE_BUDGET_TOKENS,
    ChatFileContext,
    build_file_context_async,
)
from app.modules.conversation.chat_prompts import (
    MODE_WORK,
    TOOL_BUDGET_EXHAUSTED_PROMPT,
    build_messages,
)
from app.modules.conversation.citations import citation_status, extract_citations
from app.modules.conversation.schemas import ChatRequest
from app.modules.conversation.tool_registry import (
    RegisteredTool,
    ToolRegistry,
    build_tool_registry,
)
from app.modules.mcp import service as mcp_service
from app.modules.model import service as model_service
from app.modules.rag.query import build_retrieval_queries, build_retrieval_query
from app.modules.skill import service as skill_service
from app.modules.task import service as task_service
from app.modules.workspace import service as workspace_service
from app.shared.defaults import DEFAULT_MAX_TOKENS, DEFAULT_TEMPERATURE
from app.shared.usage import add_usage

logger = logging.getLogger("mousehole.chat")

MAX_TOOL_ROUNDS = 4
_MARKUP_BUFFER_LIMIT = 80
_CLEAN_SLICE_SIZE = 60


@dataclass(frozen=True, slots=True)
class ChatTurnEvent:
    event: str
    data: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ChatTurnPlan:
    task_id: uuid.UUID
    conversation_id: uuid.UUID
    provider: str
    model: str
    mode: str
    work_mode: bool
    file_context: ChatFileContext | None
    messages_tools: list[dict[str, Any]]
    messages_plain: list[dict[str, Any]]
    temperature: float
    max_tokens: int
    disable_thinking: bool
    skill_meta: dict | None
    # 本轮资料上下文的来源路径与降级原因，用于 SSE/消息元数据透出。
    context_kind: str | None
    context_degraded_reason: str | None
    tool_registry: ToolRegistry
    tool_degraded_reason: str | None
    request_started: float


@dataclass(slots=True)
class _ModelStepResult:
    text: str = ""
    reasoning: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    usage: dict[str, int] | None = None
    finish_reason: str | None = None
    markup_detected: bool = False
    emitted_text: bool = False


@dataclass(slots=True)
class _TurnAccumulator:
    chunks: list[str] = field(default_factory=list)
    reasoning_chunks: list[str] = field(default_factory=list)
    usage: dict[str, int] | None = None
    created_artifacts: list[str] = field(default_factory=list)
    tool_trace: list[dict[str, Any]] = field(default_factory=list)
    degraded: list[dict[str, Any]] = field(default_factory=list)
    tools_ok: bool = False
    finish_reason: str | None = None
    emitted_visible_text: bool = False


def _new_accumulator(plan: ChatTurnPlan) -> _TurnAccumulator:
    degraded: list[dict[str, Any]] = []
    if plan.context_degraded_reason:
        degraded.append({"kind": "context", "reason": plan.context_degraded_reason})
    if plan.tool_degraded_reason:
        degraded.append({"kind": "tools", "reason": plan.tool_degraded_reason})
    return _TurnAccumulator(degraded=degraded, tools_ok=plan.work_mode)


async def _stream_with_heartbeat(stream: AsyncIterator[dict[str, Any]]) -> AsyncIterator[dict[str, Any]]:
    """逐个产出模型事件；模型静默超过 2 秒时发送思考心跳。"""
    iterator = stream.__aiter__()
    pending = asyncio.ensure_future(iterator.__anext__())
    try:
        while True:
            done_set, _ = await asyncio.wait({pending}, timeout=2.0)
            if not done_set:
                yield {"type": "thinking"}
                continue
            try:
                event = pending.result()
            except StopAsyncIteration:
                return
            yield event
            pending = asyncio.ensure_future(iterator.__anext__())
    finally:
        if not pending.done():
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
        aclose = getattr(iterator, "aclose", None) or getattr(stream, "aclose", None)
        if callable(aclose):
            try:
                await aclose()
            except Exception:  # noqa: BLE001 - best-effort stream cleanup
                pass


def _merge_tool_call_delta(partials: dict[int, dict[str, Any]], event: dict[str, Any]) -> None:
    index = int(event.get("index", 0))
    entry = partials.setdefault(index, {"id": "", "name": "", "arguments": ""})
    if event.get("id"):
        entry["id"] = str(event["id"])
    if event.get("name"):
        entry["name"] += str(event["name"])
    arg_piece = event.get("arguments")
    if arg_piece is not None:
        if isinstance(arg_piece, str):
            entry["arguments"] += arg_piece
        else:
            entry["arguments"] += json.dumps(arg_piece, ensure_ascii=False)


def _assemble_tool_calls(partials: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    assembled: list[dict[str, Any]] = []
    for index in sorted(partials):
        entry = partials[index]
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        assembled.append(
            {
                "id": str(entry.get("id") or f"call_{index}"),
                "name": name,
                "arguments": str(entry.get("arguments") or ""),
            }
        )
    return assembled


def _parse_tool_arguments(raw_args: Any) -> tuple[dict[str, Any] | None, str | None]:
    if raw_args is None or raw_args == "":
        return {}, None
    if isinstance(raw_args, dict):
        return raw_args, None
    try:
        decoded = json.loads(raw_args)
    except (json.JSONDecodeError, TypeError) as exc:
        return None, f"工具参数不是合法的 JSON（{exc}），请修正参数格式后重试"
    if isinstance(decoded, dict):
        return decoded, None
    return None, "工具参数必须是 JSON 对象（object），请修正参数格式后重试"


def _open_model_stream(
    plan: ChatTurnPlan,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    thinking: bool | None = None,
) -> AsyncIterator[dict[str, Any]]:
    return model_service.stream_chat(
        plan.provider,
        plan.model,
        messages,
        tools=tools,
        temperature=plan.temperature,
        max_tokens=plan.max_tokens,
        thinking=thinking,
    )


def _format_first_delta(text: str, acc: _TurnAccumulator) -> str:
    if acc.emitted_visible_text and text.strip():
        return "\n\n" + text
    return text


async def _run_model_step(
    plan: ChatTurnPlan,
    messages: list[dict[str, Any]],
    acc: _TurnAccumulator,
    step: _ModelStepResult,
    *,
    tools: list[dict[str, Any]] | None = None,
    thinking: bool | None = None,
) -> AsyncIterator[ChatTurnEvent]:
    """执行一次流式模型调用，缓冲前 80 字符以拦截原始工具标记并汇总 tool_call_delta。"""
    buffer = ""
    emitted = False
    text_parts: list[str] = []
    reasoning_parts: list[str] = []
    partials: dict[int, dict[str, Any]] = {}
    stream = _open_model_stream(plan, messages, tools=tools, thinking=thinking)
    async with aclosing(_stream_with_heartbeat(stream)) as events:
        async for event in events:
            etype = event["type"]
            if etype == "thinking":
                yield ChatTurnEvent("thinking", {"phase": "stream"})
            elif etype == "reasoning":
                piece = event.get("text") or ""
                if piece:
                    reasoning_parts.append(piece)
                    acc.reasoning_chunks.append(piece)
            elif etype == "tool_call_delta":
                _merge_tool_call_delta(partials, event)
            elif etype == "finish":
                step.finish_reason = event.get("reason")
                acc.finish_reason = step.finish_reason
            elif etype == "usage":
                step.usage = event.get("usage")
                acc.usage = add_usage(acc.usage, step.usage) or acc.usage
            elif etype == "delta":
                text = event.get("text") or ""
                if not text:
                    continue
                text_parts.append(text)
                if emitted:
                    acc.chunks.append(text)
                    yield ChatTurnEvent("delta", {"text": text})
                    continue
                buffer += text
                if model_service.contains_tool_markup(buffer):
                    step.markup_detected = True
                    break
                if len(buffer) >= _MARKUP_BUFFER_LIMIT:
                    display = _format_first_delta(buffer, acc)
                    acc.chunks.append(display)
                    yield ChatTurnEvent("delta", {"text": display})
                    emitted = True
                    acc.emitted_visible_text = True
    if not step.markup_detected and not emitted and buffer:
        display = _format_first_delta(buffer, acc)
        acc.chunks.append(display)
        yield ChatTurnEvent("delta", {"text": display})
        emitted = True
        if buffer.strip():
            acc.emitted_visible_text = True
    step.text = "".join(text_parts)
    step.reasoning = "".join(reasoning_parts)
    step.tool_calls = _assemble_tool_calls(partials)
    step.emitted_text = emitted


def _append_assistant_tool_message(
    messages: list[dict[str, Any]],
    step: _ModelStepResult,
) -> None:
    assistant_tool_calls = [
        {
            "id": call["id"],
            "type": "function",
            "function": {
                "name": call["name"],
                "arguments": call["arguments"] if call["arguments"] else "{}",
            },
        }
        for call in step.tool_calls
    ]
    message: dict[str, Any] = {
        "role": "assistant",
        "content": step.text,
        "tool_calls": assistant_tool_calls,
    }
    if step.reasoning:
        message["reasoning_content"] = step.reasoning
    messages.append(message)


def _record_tool_outcome(
    messages: list[dict[str, Any]],
    acc: _TurnAccumulator,
    call: dict[str, Any],
    registered: RegisteredTool | None,
    outcome: dict[str, Any],
    *,
    approval_state: str,
) -> ChatTurnEvent:
    source_kind = registered.kind if registered else "builtin"
    server_name = registered.server_name if registered else None
    display_name = registered.display_name if registered else call["name"]
    summary = str(outcome.get("summary") or "")
    ok = bool(outcome.get("ok"))
    acc.tool_trace.append(
        {
            "name": call["name"],
            "ok": ok,
            "summary": summary,
            "source": source_kind,
            "server_name": server_name,
            "display_name": display_name,
            "approval": approval_state,
        }
    )
    messages.append(
        {
            "role": "tool",
            "tool_call_id": call["id"],
            "content": json.dumps(outcome, ensure_ascii=False),
        }
    )
    return ChatTurnEvent(
        "tool_result",
        {
            "name": call["name"],
            "ok": ok,
            "summary": summary,
            "source": source_kind,
            "server_name": server_name,
            "display_name": display_name,
            "approval": approval_state,
            "artifact_id": outcome.get("artifact_id"),
        },
    )


async def _await_tool_approval(
    plan: ChatTurnPlan,
    registered: RegisteredTool,
    arguments: dict[str, Any],
    decision_box: list[Any],
) -> AsyncIterator[ChatTurnEvent]:
    approval_req = approval_manager.create(plan.task_id, registered, arguments)
    wait_task: asyncio.Task[Any] | None = None
    try:
        yield ChatTurnEvent(
            "tool_approval_required",
            {
                "approval_id": approval_req.id,
                "name": registered.exposed_name,
                "display_name": registered.display_name,
                "server_id": registered.server_id,
                "server_name": registered.server_name,
                "raw_tool_name": registered.raw_tool_name,
                "arguments": approval_req.preview_arguments,
                "risk_level": registered.risk_level,
                "expires_in": int(approval_req.timeout_seconds),
            },
        )
        wait_task = asyncio.create_task(approval_manager.wait(approval_req.id))
        while True:
            done_set, _ = await asyncio.wait({wait_task}, timeout=2.0)
            if done_set:
                resolution = wait_task.result()
                break
            yield ChatTurnEvent("thinking", {"phase": "approval"})
    finally:
        if wait_task is not None and not wait_task.done():
            wait_task.cancel()
            await asyncio.gather(wait_task, return_exceptions=True)
        approval_manager.cancel_pending(approval_req.id)
    decision_box.append(resolution)
    yield ChatTurnEvent(
        "tool_approval_resolved",
        {
            "approval_id": approval_req.id,
            "name": registered.exposed_name,
            "decision": resolution.decision,
            "reason": resolution.reason,
        },
    )


def _format_denial_summary(resolution: Any) -> str:
    if resolution.decision == "timeout":
        return "审批超时，已自动拒绝执行该外部工具"
    if resolution.reason:
        return f"用户拒绝执行该外部工具：{resolution.reason}"
    return "用户拒绝执行该外部工具"


def _check_live_tool_policy(
    registered: RegisteredTool | None,
) -> tuple[str, dict[str, Any] | None]:
    """Re-check live MCP policy mid-turn; returns (effective_policy, deny_outcome)."""
    if registered is None:
        return "allow", None
    if registered.kind != "mcp" or not registered.server_id:
        return registered.effective_policy, None
    live_policy, deny_reason = mcp_service.resolve_live_tool_policy(
        registered.server_id, registered.raw_tool_name
    )
    if live_policy is None or live_policy == "deny":
        return "deny", {
            "ok": False,
            "summary": deny_reason or f"工具「{registered.raw_tool_name}」已被禁用",
            "content": "",
            "is_error": True,
            "truncated": False,
        }
    return live_policy, None


async def _execute_single_tool_call(
    plan: ChatTurnPlan,
    factory: sessionmaker[Session],
    messages: list[dict[str, Any]],
    acc: _TurnAccumulator,
    call: dict[str, Any],
) -> AsyncIterator[ChatTurnEvent]:
    registered = plan.tool_registry.get(call["name"])
    arguments, parse_error = _parse_tool_arguments(call.get("arguments"))
    if parse_error is not None or arguments is None:
        outcome = {
            "ok": False,
            "summary": parse_error or "工具参数解析失败，请修正后重试",
            "error": "invalid_tool_arguments",
        }
        yield _record_tool_outcome(messages, acc, call, registered, outcome, approval_state="auto")
        return
    effective_policy, deny_outcome = _check_live_tool_policy(registered)
    if deny_outcome is not None:
        yield _record_tool_outcome(messages, acc, call, registered, deny_outcome, approval_state="auto")
        return
    approval_state = "auto"
    approved_by_user = False
    if registered is not None and effective_policy == "ask":
        decision_box: list[Any] = []
        async with aclosing(
            _await_tool_approval(plan, registered, arguments, decision_box)
        ) as approval_events:
            async for ev in approval_events:
                yield ev
        resolution = decision_box[0]
        approval_state = resolution.decision
        if resolution.decision != "approved":
            outcome = {
                "ok": False,
                "summary": _format_denial_summary(resolution),
                "approval": resolution.decision,
            }
            yield _record_tool_outcome(
                messages, acc, call, registered, outcome, approval_state=approval_state
            )
            return
        approved_by_user = True
    yield ChatTurnEvent(
        "tool_call",
        {
            "name": call["name"],
            "display_name": registered.display_name if registered else call["name"],
            "source": registered.kind if registered else "builtin",
            "server_name": registered.server_name if registered else None,
            "arguments": sanitize_arguments(arguments),
        },
    )
    with factory() as tool_session:
        task_row = task_service.get_task(tool_session, plan.task_id)
        outcome = await chat_tools.execute_registered_tool(
            tool_session,
            task_row,
            plan.tool_registry,
            call["name"],
            arguments,
            conversation_id=plan.conversation_id,
            file_context=plan.file_context,
            approved=approved_by_user,
        )
    if outcome.get("artifact_id"):
        acc.created_artifacts.append(outcome["artifact_id"])
    yield _record_tool_outcome(messages, acc, call, registered, outcome, approval_state=approval_state)


async def _execute_tool_calls(
    plan: ChatTurnPlan,
    factory: sessionmaker[Session],
    messages: list[dict[str, Any]],
    acc: _TurnAccumulator,
    step: _ModelStepResult,
) -> AsyncIterator[ChatTurnEvent]:
    _append_assistant_tool_message(messages, step)
    for call in step.tool_calls:
        async with aclosing(
            _execute_single_tool_call(plan, factory, messages, acc, call)
        ) as tool_events:
            async for event in tool_events:
                yield event


async def _recover_clean_answer(
    plan: ChatTurnPlan,
    target_messages: list[dict[str, Any]],
    acc: _TurnAccumulator,
) -> str | None:
    """去除原始工具标记的兜底回答；仅在流式结果泄漏标记文本时调用。"""
    for _attempt in range(2):
        outcome = await model_service.complete_chat(
            plan.provider,
            plan.model,
            target_messages,
            temperature=plan.temperature,
            max_tokens=plan.max_tokens,
        )
        acc.usage = add_usage(acc.usage, outcome.get("usage")) or acc.usage
        candidate = (outcome.get("content") or "").strip()
        if candidate and not model_service.contains_tool_markup(candidate):
            return candidate
    return None


async def _resolve_markup_recovery(
    plan: ChatTurnPlan,
    messages: list[dict[str, Any]],
    acc: _TurnAccumulator,
    ok_box: list[bool],
) -> AsyncIterator[ChatTurnEvent]:
    if not acc.emitted_visible_text:
        acc.chunks.clear()
    clean = await _recover_clean_answer(plan, messages, acc)
    if clean is None:
        ok_box.append(False)
        yield ChatTurnEvent(
            "error",
            {
                "code": "invalid_final_answer",
                "message": "模型返回了无法解析的工具调用文本，请重试",
            },
        )
        return
    for index in range(0, len(clean), _CLEAN_SLICE_SIZE):
        piece = clean[index : index + _CLEAN_SLICE_SIZE]
        if index == 0:
            piece = _format_first_delta(piece, acc)
            acc.emitted_visible_text = True
        acc.chunks.append(piece)
        yield ChatTurnEvent("delta", {"text": piece})
    ok_box.append(True)


async def _retry_without_thinking(
    plan: ChatTurnPlan,
    messages: list[dict[str, Any]],
    acc: _TurnAccumulator,
    *,
    tools: list[dict[str, Any]] | None = None,
) -> AsyncIterator[ChatTurnEvent]:
    logger.warning(
        "chat stream produced reasoning without visible content "
        "(%s/%s, finish=%s, reasoning_chars=%d, max_tokens=%s); "
        "retrying without thinking",
        plan.provider,
        plan.model,
        acc.finish_reason,
        sum(len(piece) for piece in acc.reasoning_chunks),
        plan.max_tokens,
    )
    retry_step = _ModelStepResult()
    async for ev in _run_model_step(
        plan, messages, acc, retry_step, tools=tools, thinking=False
    ):
        yield ev


def _persist_assistant_turn(
    plan: ChatTurnPlan,
    factory: sessionmaker[Session],
    acc: _TurnAccumulator,
    content: str,
    citations: list[dict[str, Any]],
    citation_info: dict[str, Any],
) -> tuple[uuid.UUID, dict[str, int] | None]:
    with factory() as persist_session:
        conversation_row = conversation_service.get_conversation(
            persist_session, plan.conversation_id
        )
        task_row = task_service.get_task(persist_session, plan.task_id)
        assistant = conversation_service.append_message(
            persist_session,
            conversation_row,
            role="assistant",
            content=content,
            usage=acc.usage,
            metadata={
                "tools": acc.tool_trace,
                "mode": plan.mode,
                "reasoning_content": "".join(acc.reasoning_chunks) or None,
                "duration_ms": int((time.monotonic() - plan.request_started) * 1000),
                "skill": plan.skill_meta,
                "artifacts": len(acc.created_artifacts),
                "citations": citations,
                "citation_status": citation_info["status"],
                "invalid_source_ids": citation_info["invalid_source_ids"],
                "context": {
                    "kind": plan.context_kind,
                    "degraded_reason": plan.context_degraded_reason,
                },
                "degraded": acc.degraded,
            },
        )
        task_usage = conversation_service.bump_task_usage(
            persist_session, task_row, acc.usage
        )
        message_id = assistant.id
        if acc.created_artifacts:
            artifact_service.attach_source_message(
                persist_session,
                [uuid.UUID(item) for item in acc.created_artifacts],
                message_id,
            )
        persist_session.commit()
    return message_id, task_usage


async def _finalize_and_persist(
    plan: ChatTurnPlan,
    factory: sessionmaker[Session],
    acc: _TurnAccumulator,
) -> AsyncIterator[ChatTurnEvent]:
    content = "".join(acc.chunks).strip()
    if not content:
        logger.warning(
            "chat stream ended with empty content (%s/%s, finish=%s, reasoning_chars=%d, max_tokens=%s)",
            plan.provider,
            plan.model,
            acc.finish_reason,
            sum(len(piece) for piece in acc.reasoning_chunks),
            plan.max_tokens,
        )
        if acc.reasoning_chunks:
            yield ChatTurnEvent(
                "error",
                {
                    "code": "reasoning_exhausted",
                    "message": (
                        f"模型在思考阶段耗尽了最大输出上限（max_tokens={plan.max_tokens}），"
                        "未能输出正式回答；请在右侧「配置」中调高 Max Tokens 后重试"
                    ),
                },
            )
        else:
            yield ChatTurnEvent(
                "error",
                {"code": "empty_response", "message": "模型没有返回任何内容"},
            )
        return
    citations = extract_citations(content, plan.file_context)
    citation_info = citation_status(content, plan.file_context)
    try:
        message_id, task_usage = _persist_assistant_turn(
            plan, factory, acc, content, citations, citation_info
        )
    except Exception as exc:  # noqa: BLE001 - 保存失败必须显式报错
        yield ChatTurnEvent(
            "error",
            {
                "code": "persist_failed",
                "message": f"回复已生成但保存失败：{exc.__class__.__name__}",
            },
        )
        return
    yield ChatTurnEvent(
        "done",
        {
            "message_id": str(message_id),
            "usage": acc.usage,
            "task_usage": task_usage,
            "tools_enabled": acc.tools_ok,
            "mode": plan.mode,
            "artifacts": acc.created_artifacts,
            "citations": citations,
            "citation_status": citation_info["status"],
            "context_kind": plan.context_kind,
            "degraded": acc.degraded,
        },
    )


def _resolve_generation_params(task: Any, workspace: Any) -> tuple[float, int]:
    temperature = (
        task.temperature if task.temperature is not None else workspace.default_temperature
    )
    max_tokens = (
        task.max_tokens if task.max_tokens is not None else workspace.default_max_tokens
    )
    return (
        DEFAULT_TEMPERATURE if temperature is None else temperature,
        DEFAULT_MAX_TOKENS if max_tokens is None else max_tokens,
    )


def _trim_history_to_budget(history: list, budget_tokens: int) -> list:
    """按 Token 软预算从最旧消息裁剪历史，始终保留最近至少 2 条消息（含本轮提问）。"""
    if len(history) <= 2 or budget_tokens <= 0:
        return history
    kept: list = []
    used = 0
    for msg in reversed(history):
        msg_tokens = max(1, estimate_tokens(getattr(msg, "content", "") or ""))
        if len(kept) >= 2 and used + msg_tokens > budget_tokens:
            break
        kept.append(msg)
        used += msg_tokens
    kept.reverse()
    return kept


def _build_turn_messages(
    task: Any,
    history: list[Any],
    file_context: ChatFileContext | None,
    skill: Any,
    mode: str,
    tool_registry: ToolRegistry,
    supports_reasoning: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    work_mode = mode == MODE_WORK
    history_missing_reasoning = any(
        item.role == "assistant" and not (item.message_metadata or {}).get("reasoning_content")
        for item in history
    )
    include_reasoning = work_mode and supports_reasoning and not history_missing_reasoning
    disable_thinking = work_mode and supports_reasoning and history_missing_reasoning
    file_text = file_context.text if file_context else None
    messages_tools = build_messages(
        task, history, file_text, skill,
        include_tools=True, mode=mode,
        include_reasoning=include_reasoning, tool_registry=tool_registry,
    )
    messages_plain = build_messages(
        task, history, file_text, skill, include_tools=False, mode=mode
    )
    return messages_tools, messages_plain, disable_thinking


async def prepare_chat_turn(
    session: Session,
    task_id: uuid.UUID,
    payload: ChatRequest,
    *,
    session_factory: sessionmaker[Session] | None = None,
) -> ChatTurnPlan:
    """请求开始前完成准备；失败在这里抛出，由 API 返回正常的 HTTP 错误。"""
    request_started = time.monotonic()
    task = task_service.get_task(session, task_id)
    provider, model, model_config = model_service.resolve_model(
        task.model_provider, task.model_name, payload.provider, payload.model
    )
    capability_config = {"name": provider, **(model_config or {})}
    if model_config and model_config.get("name"):
        capability_config["name"] = model_config["name"]
    supports_reasoning = model_service.supports_reasoning_history(capability_config)
    skill = skill_service.resolve_skill(session, payload.skill_id) if payload.skill_id else None
    conversation = conversation_service.get_or_create_conversation(session, task)
    workspace = workspace_service.get_workspace(session, task.workspace_id)
    context_budget = workspace.context_budget_tokens or get_settings().default_context_budget_tokens
    file_budget = max(4_000, min(CHAT_FILE_BUDGET_TOKENS, context_budget - 6_000))
    history_before = conversation_service.list_recent_messages(
        session, conversation.id,
        limit=get_settings().chat_history_limit,
        min_sequence=conversation.context_start_sequence,
    )
    file_context = await build_file_context_async(
        session, task, skill, payload.file_ids,
        budget_tokens=file_budget,
        query=build_retrieval_query(payload.content, history_before),
        retrieval_queries=build_retrieval_queries(payload.content, history_before),
        session_factory=session_factory,
    )
    skill_meta = {"id": skill.id, "name": skill.name} if skill is not None else None
    user_metadata = {
        "skill": skill_meta,
        "files": [
            item
            for item in (file_context.files if file_context else [])
            if item.get("source") in ("task_added", "temporary")
        ],
        "mode": payload.mode,
    }
    conversation_service.append_message(
        session, conversation, role="user", content=payload.content, metadata=user_metadata
    )
    session.commit()
    history = conversation_service.list_recent_messages(
        session, conversation.id,
        limit=get_settings().chat_history_limit,
        min_sequence=conversation.context_start_sequence,
    )
    file_tokens = estimate_tokens(file_context.text) if file_context else 0
    history_budget = max(4_000, context_budget - file_tokens - 4_000)
    history = _trim_history_to_budget(history, history_budget)
    work_mode = payload.mode == MODE_WORK
    tool_registry = (
        build_tool_registry(chat_tools.TOOL_SPECS, payload.mcp_server_ids)
        if work_mode
        else ToolRegistry([])
    )
    messages_tools, messages_plain, disable_thinking = _build_turn_messages(
        task, history, file_context, skill, payload.mode, tool_registry, supports_reasoning
    )
    temperature, max_tokens = _resolve_generation_params(task, workspace)
    return ChatTurnPlan(
        task_id=task_id, conversation_id=conversation.id,
        provider=provider, model=model, mode=payload.mode, work_mode=work_mode,
        file_context=file_context, messages_tools=messages_tools, messages_plain=messages_plain,
        temperature=temperature, max_tokens=max_tokens,
        disable_thinking=disable_thinking, skill_meta=skill_meta,
        context_kind=file_context.kind if file_context is not None else None,
        context_degraded_reason=file_context.degraded_reason if file_context is not None else None,
        tool_registry=tool_registry, tool_degraded_reason=tool_registry.degraded_reason,
        request_started=request_started,
    )


async def _run_plain_chat_mode(
    plan: ChatTurnPlan,
    messages: list[dict[str, Any]],
    acc: _TurnAccumulator,
    done_box: list[bool],
) -> AsyncIterator[ChatTurnEvent]:
    step = _ModelStepResult()
    async for ev in _run_model_step(plan, messages, acc, step):
        yield ev
    if step.markup_detected:
        ok_box: list[bool] = []
        async for ev in _resolve_markup_recovery(plan, messages, acc, ok_box):
            yield ev
        done_box.append(bool(ok_box and ok_box[0]))
        return
    if not "".join(acc.chunks).strip() and acc.reasoning_chunks:
        async for ev in _retry_without_thinking(plan, messages, acc):
            yield ev
    done_box.append(True)


async def _handle_step_error(
    plan: ChatTurnPlan,
    acc: _TurnAccumulator,
    exc: Exception,
    round_idx: int,
    status_box: list[str],
) -> AsyncIterator[ChatTurnEvent]:
    has_side_effects = bool(acc.tool_trace or acc.created_artifacts)
    if round_idx == 0 and not has_side_effects:
        logger.warning(
            "initial tool stream failed; falling back to plain chat (%s): %s",
            exc.__class__.__name__,
            getattr(exc, "details", None),
        )
        acc.tools_ok = False
        acc.degraded.append(
            {
                "kind": "tools",
                "reason": f"工具调用不可用（{exc.__class__.__name__}），本轮已降级为普通对话",
            }
        )
        plain_step = _ModelStepResult()
        async for ev in _run_model_step(plan, list(plan.messages_plain), acc, plain_step):
            yield ev
        status_box.append("fallback_done")
        return
    logger.warning(
        "work-mode stream failed after tool activity (%s/%s): %s (trace=%d, artifacts=%d)",
        plan.provider,
        plan.model,
        exc.__class__.__name__,
        len(acc.tool_trace),
        len(acc.created_artifacts),
    )
    acc.degraded.append(
        {
            "kind": "tools",
            "reason": f"工具轮次执行中断（{exc.__class__.__name__}），已保留前序审计记录",
        }
    )
    status_box.append("abort")
    yield ChatTurnEvent(
        "error",
        {
            "code": getattr(exc, "code", "provider_error"),
            "message": getattr(exc, "message", str(exc)),
            "artifacts": list(acc.created_artifacts),
            "tools": list(acc.tool_trace),
            "degraded": list(acc.degraded),
        },
    )


async def _run_work_loop(
    plan: ChatTurnPlan,
    factory: sessionmaker[Session],
    messages: list[dict[str, Any]],
    acc: _TurnAccumulator,
    done_box: list[bool],
) -> AsyncIterator[ChatTurnEvent]:
    thinking_flag = False if plan.disable_thinking else None
    exhausted_budget = True
    for round_idx in range(MAX_TOOL_ROUNDS):
        step = _ModelStepResult()
        step_tools = plan.tool_registry.function_specs() if acc.tools_ok else None
        try:
            async with aclosing(
                _run_model_step(
                    plan, messages, acc, step, tools=step_tools, thinking=thinking_flag
                )
            ) as step_events:
                async for ev in step_events:
                    yield ev
        except Exception as exc:  # noqa: BLE001 - 首轮降级，后续保留审计并显式报错
            status_box: list[str] = []
            async with aclosing(
                _handle_step_error(plan, acc, exc, round_idx, status_box)
            ) as err_events:
                async for ev in err_events:
                    yield ev
            done_box.append(status_box[0] == "fallback_done")
            return
        if step.tool_calls:
            async with aclosing(
                _execute_tool_calls(plan, factory, messages, acc, step)
            ) as calls_events:
                async for ev in calls_events:
                    yield ev
            continue
        exhausted_budget = False
        if step.markup_detected:
            ok_box: list[bool] = []
            async for ev in _resolve_markup_recovery(plan, messages, acc, ok_box):
                yield ev
            done_box.append(bool(ok_box and ok_box[0]))
            return
        if not "".join(acc.chunks).strip() and acc.reasoning_chunks and thinking_flag is None:
            async for ev in _retry_without_thinking(plan, messages, acc, tools=None):
                yield ev
        break
    if exhausted_budget:
        messages.append({"role": "system", "content": TOOL_BUDGET_EXHAUSTED_PROMPT})
        final_step = _ModelStepResult()
        async for ev in _run_model_step(plan, messages, acc, final_step, tools=None):
            yield ev
        if final_step.markup_detected:
            ok_box = []
            async for ev in _resolve_markup_recovery(plan, messages, acc, ok_box):
                yield ev
            done_box.append(bool(ok_box and ok_box[0]))
            return
    done_box.append(True)


async def run_chat_turn(
    plan: ChatTurnPlan, factory: sessionmaker[Session]
) -> AsyncIterator[ChatTurnEvent]:
    acc = _new_accumulator(plan)
    messages = list(plan.messages_tools if plan.work_mode else plan.messages_plain)
    try:
        yield ChatTurnEvent(
            "start", {"provider": plan.provider, "model": plan.model, "mode": plan.mode}
        )
        done_box: list[bool] = []
        runner = (
            _run_work_loop(plan, factory, messages, acc, done_box)
            if plan.work_mode
            else _run_plain_chat_mode(plan, messages, acc, done_box)
        )
        async with aclosing(runner) as runner_events:
            async for ev in runner_events:
                yield ev
        if not done_box or not done_box[0]:
            return
    except Exception as exc:  # noqa: BLE001 - 将 Provider 错误显式返回给客户端
        logger.warning(
            "chat stream failed (%s/%s): %s: %s",
            plan.provider,
            plan.model,
            exc.__class__.__name__,
            getattr(exc, "message", str(exc)),
        )
        yield ChatTurnEvent(
            "error",
            {
                "code": getattr(exc, "code", "provider_error"),
                "message": getattr(exc, "message", str(exc)),
            },
        )
        return
    async for ev in _finalize_and_persist(plan, factory, acc):
        yield ev
