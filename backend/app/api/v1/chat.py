# 接口职责：Chat 消息查询、上下文分界设置、SSE 流式发送。
# 说明：一轮对话的编排在 conversation.chat_turn，本层只把领域事件转成 SSE 帧。

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from contextlib import aclosing

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.deps import DbFactory, DbSession
from app.modules.conversation import service as conversation_service
from app.modules.conversation.approvals import approval_manager
from app.modules.conversation.chat_turn import (
    ChatTurnEvent,
    prepare_chat_turn,
    run_chat_turn,
)
from app.modules.conversation.schemas import (
    ChatRequest,
    ConversationContextRead,
    ConversationContextUpdate,
    TaskMessagesRead,
    ToolApprovalDecisionRead,
    ToolApprovalDecisionRequest,
)
from app.modules.task import service as task_service

router = APIRouter()


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _sse_events(
    events: AsyncIterator[ChatTurnEvent],
) -> AsyncIterator[str]:
    """把 Chat 领域事件转换为 SSE 帧。"""
    async with aclosing(events) as stream:
        async for event in stream:
            yield _sse(event.event, event.data)


@router.get("/{task_id}/messages", response_model=TaskMessagesRead)
def list_messages(task_id: uuid.UUID, db: DbSession) -> TaskMessagesRead:
    return conversation_service.list_task_messages(db, task_id)


@router.patch("/{task_id}/messages/context", response_model=ConversationContextRead)
def update_context(
    task_id: uuid.UUID,
    payload: ConversationContextUpdate,
    db: DbSession,
) -> ConversationContextRead:
    """清空或恢复聊天上下文边界。

    消息永不删除；清空只是让旧消息不再发送给模型。
    """
    task = task_service.get_task(db, task_id)
    conversation = conversation_service.set_context_cleared(
        db, task, cleared=payload.cleared
    )
    return ConversationContextRead(
        task_id=task.id,
        conversation_id=conversation.id,
        context_cleared=conversation.context_start_sequence is not None,
        context_start_sequence=conversation.context_start_sequence,
    )


@router.post(
    "/{task_id}/tool-approvals/{approval_id}",
    response_model=ToolApprovalDecisionRead,
)
def decide_tool_approval(
    task_id: uuid.UUID,
    approval_id: str,
    payload: ToolApprovalDecisionRequest,
    db: DbSession,
) -> ToolApprovalDecisionRead:
    """人工批准或拒绝当前对话挂起的外部工具调用。"""
    task_service.get_task(db, task_id)
    resolution = approval_manager.resolve(
        task_id,
        approval_id,
        approved=payload.approved,
        reason=payload.reason,
    )
    decision = "approved" if resolution.decision == "approved" else "rejected"
    return ToolApprovalDecisionRead(
        approval_id=approval_id,
        decision=decision,
        reason=resolution.reason,
    )


@router.post("/{task_id}/messages")
async def send_message(
    task_id: uuid.UUID,
    payload: ChatRequest,
    db: DbSession,
    factory: DbFactory,
) -> StreamingResponse:
    # 准备阶段在返回 StreamingResponse 之前完成，任务不存在、模型未配置等
    # 错误仍然走普通 HTTP 错误，而不是变成 SSE error。
    plan = await prepare_chat_turn(
        db, task_id, payload, session_factory=factory
    )
    return StreamingResponse(
        _sse_events(run_chat_turn(plan, factory)),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
