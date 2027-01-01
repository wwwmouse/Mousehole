# 模块职责：Conversation / Message 的数据库查询与写入（sequence 递增由这里算）。

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.conversation.models import Conversation, Message


def get_by_task(session: Session, task_id: uuid.UUID) -> Conversation | None:
    return session.scalars(
        select(Conversation).where(Conversation.task_id == task_id)
    ).first()


def create(session: Session, task_id: uuid.UUID) -> Conversation:
    conversation = Conversation(task_id=task_id)
    session.add(conversation)
    session.flush()
    return conversation


def list_messages(
    session: Session,
    conversation_id: uuid.UUID,
    *,
    limit: int | None = 200,
    min_sequence: int | None = None,
) -> list[Message]:
    if limit is not None and limit <= 0:
        return []
    stmt = select(Message).where(Message.conversation_id == conversation_id)
    if min_sequence is not None:
        stmt = stmt.where(Message.sequence >= min_sequence)
    stmt = stmt.order_by(Message.sequence)
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(session.scalars(stmt))


def list_recent_messages(
    session: Session,
    conversation_id: uuid.UUID,
    *,
    limit: int = 200,
    min_sequence: int | None = None,
) -> list[Message]:
    if limit <= 0:
        return []
    stmt = select(Message).where(Message.conversation_id == conversation_id)
    if min_sequence is not None:
        stmt = stmt.where(Message.sequence >= min_sequence)
    stmt = stmt.order_by(Message.sequence.desc()).limit(limit)
    rows = list(session.scalars(stmt))
    return list(reversed(rows))


def next_sequence(session: Session, conversation_id: uuid.UUID) -> int:
    current = session.scalar(
        select(func.max(Message.sequence)).where(
            Message.conversation_id == conversation_id
        )
    )
    return int(current or 0) + 1


def add_message(
    session: Session,
    *,
    conversation_id: uuid.UUID,
    role: str,
    content: str,
    sequence: int,
    usage: dict | None = None,
    metadata: dict | None = None,
) -> Message:
    message = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
        sequence=sequence,
        usage=usage,
        message_metadata=metadata,
    )
    session.add(message)
    session.flush()
    return message
