"""Phase 5 efficiency: clear/restore Chat context and history window regression tests."""
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import clear_settings_cache
from app.modules.conversation import repository as conversation_repository
from app.modules.conversation import service as conversation_service
from app.modules.model import service as model_service
from app.modules.task.models import Task


def _fake_resolve(task_provider, task_model, request_provider=None, request_model=None):
    return "deepseek", "deepseek-chat", {}


def _create_task(client: TestClient) -> str:
    created = client.post("/api/v1/tasks", json={"title": "context test"})
    assert created.status_code == 201, created.text
    return created.json()["id"]


def _send(client: TestClient, task_id: str, content: str) -> None:
    with client.stream(
        "POST",
        f"/api/v1/tasks/{task_id}/messages",
        json={"content": content, "mode": "chat"},
    ) as response:
        assert response.status_code == 200
        "".join(response.iter_text())


def test_clear_and_restore_chat_context(client: TestClient, monkeypatch) -> None:
    captured: list[list[dict]] = []

    async def fake_stream(
        provider, model, messages, *, tools=None, temperature=None, max_tokens=None, thinking=None
    ):
        captured.append(messages)
        yield {"type": "delta", "text": "ok"}

    monkeypatch.setattr(model_service, "resolve_model", _fake_resolve)
    monkeypatch.setattr(model_service, "stream_chat", fake_stream)
    task_id = _create_task(client)

    _send(client, task_id, "first question")
    _send(client, task_id, "second question")

    # Clear: older messages stay in the database but are not sent to the model.
    cleared = client.patch(
        f"/api/v1/tasks/{task_id}/messages/context", json={"cleared": True}
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["context_cleared"] is True
    assert cleared.json()["context_start_sequence"] is not None

    stored = client.get(f"/api/v1/tasks/{task_id}/messages").json()
    assert stored["context_cleared"] is True
    assert stored["context_start_sequence"] == cleared.json()["context_start_sequence"]
    assert len(stored["messages"]) == 4  # nothing is deleted

    _send(client, task_id, "after clear")
    after_clear = captured[-1]
    assert "after clear" in str(after_clear)
    assert "first question" not in str(after_clear)
    assert "second question" not in str(after_clear)

    # Restore: old history is sent again.
    restored = client.patch(
        f"/api/v1/tasks/{task_id}/messages/context", json={"cleared": False}
    )
    assert restored.status_code == 200
    assert restored.json()["context_cleared"] is False
    assert restored.json()["context_start_sequence"] is None

    _send(client, task_id, "after restore")
    after_restore = captured[-1]
    assert "first question" in str(after_restore)
    assert "second question" in str(after_restore)
    assert "after clear" in str(after_restore)


def test_list_recent_messages_returns_latest_in_ascending_order(
    db_session: Session, workspace
) -> None:
    task = Task(workspace_id=workspace.id, title="recent window test")
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)

    conversation = conversation_service.get_or_create_conversation(db_session, task)
    for seq in range(1, 11):
        role = "user" if seq % 2 == 1 else "assistant"
        conversation_repository.add_message(
            db_session,
            conversation_id=conversation.id,
            role=role,
            content=f"msg-{seq}",
            sequence=seq,
        )
    db_session.commit()

    recent = conversation_service.list_recent_messages(
        db_session, conversation.id, limit=4
    )
    assert [m.sequence for m in recent] == [7, 8, 9, 10]
    assert [m.content for m in recent] == ["msg-7", "msg-8", "msg-9", "msg-10"]

    bounded_tail = conversation_service.list_recent_messages(
        db_session, conversation.id, limit=4, min_sequence=9
    )
    assert [m.sequence for m in bounded_tail] == [9, 10]

    bounded_window = conversation_service.list_recent_messages(
        db_session, conversation.id, limit=4, min_sequence=5
    )
    assert [m.sequence for m in bounded_window] == [7, 8, 9, 10]

    assert (
        conversation_service.list_recent_messages(
            db_session, conversation.id, limit=0
        )
        == []
    )
    assert (
        conversation_service.list_recent_messages(
            db_session, conversation.id, limit=-2
        )
        == []
    )

    all_messages = conversation_repository.list_messages(
        db_session, conversation.id, limit=None
    )
    assert [m.sequence for m in all_messages] == list(range(1, 11))
    oldest_three = conversation_repository.list_messages(
        db_session, conversation.id, limit=3
    )
    assert [m.sequence for m in oldest_three] == [1, 2, 3]


def test_chat_turn_exceeding_history_limit_includes_newest_user_prompt(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.setenv("CHAT_HISTORY_LIMIT", "4")
    clear_settings_cache()

    captured: list[list[dict]] = []

    async def fake_stream(
        provider, model, messages, *, tools=None, temperature=None, max_tokens=None, thinking=None
    ):
        captured.append(messages)
        yield {"type": "delta", "text": f"reply-{len(captured)}"}

    monkeypatch.setattr(model_service, "resolve_model", _fake_resolve)
    monkeypatch.setattr(model_service, "stream_chat", fake_stream)

    task_id = _create_task(client)

    # 3 prior turns = 6 stored messages, exceeding CHAT_HISTORY_LIMIT=4.
    _send(client, task_id, "turn-1")
    _send(client, task_id, "turn-2")
    _send(client, task_id, "turn-3")
    _send(client, task_id, "turn-4")

    latest_non_system = [m for m in captured[-1] if m["role"] != "system"]
    assert len(latest_non_system) == 4
    assert latest_non_system[-1]["role"] == "user"
    assert latest_non_system[-1]["content"] == "turn-4"
    contents = [m["content"] for m in latest_non_system]
    assert contents == ["reply-2", "turn-3", "reply-3", "turn-4"]
    assert "turn-1" not in contents
    assert "turn-2" not in contents


def test_list_task_messages_returns_all_messages_beyond_200(
    client: TestClient, db_session: Session
) -> None:
    task_id = _create_task(client)
    task = db_session.get(Task, uuid.UUID(task_id))
    assert task is not None
    conversation = conversation_service.get_or_create_conversation(db_session, task)

    total = 205
    for seq in range(1, total + 1):
        conversation_repository.add_message(
            db_session,
            conversation_id=conversation.id,
            role="user" if seq % 2 == 1 else "assistant",
            content=f"message-{seq}",
            sequence=seq,
        )
    db_session.commit()

    response = client.get(f"/api/v1/tasks/{task_id}/messages")
    assert response.status_code == 200, response.text
    payload = response.json()
    messages = payload["messages"]
    assert len(messages) == total
    assert [m["sequence"] for m in messages] == list(range(1, total + 1))
    assert messages[0]["content"] == "message-1"
    assert messages[-1]["content"] == "message-205"
