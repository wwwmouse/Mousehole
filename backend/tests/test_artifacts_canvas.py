from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.artifact import service as artifact_service
from app.modules.model import service as model_service
from app.modules.task import schemas as task_schemas
from app.modules.task import service as task_service


def _seed_series(db_session: Session):
    task = task_service.create_task(
        db_session,
        task_schemas.TaskCreate(title="Canvas 测试任务"),
    )
    series = artifact_service.get_or_create_series(db_session, task, "测试报告")
    v1 = artifact_service.append_artifact(
        db_session,
        series,
        title="测试报告",
        content="# 测试报告\n\n第一段结论。\n\n第二段现状。",
        source_type="chat",
    )
    db_session.commit()
    return task, series, v1


def test_create_manual_version_and_switch_current(
    client: TestClient, db_session: Session
) -> None:
    _task, series, v1 = _seed_series(db_session)

    # 1. 创建手动编辑版本 v2，v1 保留且 current 切到 v2
    resp_v2 = client.post(
        f"/api/v1/artifact-series/{series.id}/versions",
        json={
            "content": "# 测试报告\n\n第一段更新结论。\n\n第二段现状。",
            "title": "测试报告",
            "source_type": "manual",
        },
    )
    assert resp_v2.status_code == 201
    v2_data = resp_v2.json()
    assert v2_data["version"] == 2
    assert v2_data["source_type"] == "manual"

    detail = client.get(f"/api/v1/artifact-series/{series.id}").json()
    assert detail["current_artifact_id"] == v2_data["id"]
    assert len(detail["artifacts"]) == 2
    assert detail["artifacts"][0]["content"].endswith("第二段现状。")

    # 2. 切回 v1 为当前版本
    resp_cur = client.put(
        f"/api/v1/artifact-series/{series.id}/current",
        json={"artifact_id": str(v1.id)},
    )
    assert resp_cur.status_code == 200
    assert resp_cur.json()["current_artifact_id"] == str(v1.id)

    # 3. 传入不存在的 artifact_id 应返回 422
    bad_cur = client.put(
        f"/api/v1/artifact-series/{series.id}/current",
        json={"artifact_id": str(uuid.uuid4())},
    )
    assert bad_cur.status_code == 422


def test_rewrite_artifact_selection_preview_does_not_mutate_db(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    _task, series, v1 = _seed_series(db_session)

    def _fake_resolve(task_provider, task_model, **kwargs):
        return ("deepseek", "deepseek-chat", {"name": "deepseek", "kind": "openai"})

    async def _fake_complete(provider, model, messages, **kwargs):
        return {
            "content": "第一段经过数据补充的严谨结论。",
            "tool_calls": [],
            "usage": {"prompt_tokens": 10, "completion_tokens": 12, "total_tokens": 22},
        }

    monkeypatch.setattr(model_service, "resolve_model", _fake_resolve)
    monkeypatch.setattr(model_service, "complete_chat", _fake_complete)

    resp = client.post(
        f"/api/v1/artifacts/{v1.id}/rewrite",
        json={
            "selected_text": "第一段结论。",
            "instruction": "补充数据并改写为更严谨的表达",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["original_text"] == "第一段结论。"
    assert body["rewritten_text"] == "第一段经过数据补充的严谨结论。"
    assert "第一段经过数据补充的严谨结论。" in body["merged_content"]
    assert "第二段现状。" in body["merged_content"]
    assert body["provider"] == "deepseek"
    assert body["model"] == "deepseek-chat"

    # 数据库版本数量与 v1 原文均未被改写接口直接改动
    detail = client.get(f"/api/v1/artifact-series/{series.id}").json()
    assert len(detail["artifacts"]) == 1
    assert detail["artifacts"][0]["content"] == v1.content


def test_rewrite_missing_selection_returns_422(
    client: TestClient, db_session: Session
) -> None:
    _task, _series, v1 = _seed_series(db_session)
    resp = client.post(
        f"/api/v1/artifacts/{v1.id}/rewrite",
        json={
            "selected_text": "根本不存在的段落文本",
            "instruction": "精简",
        },
    )
    assert resp.status_code == 422
