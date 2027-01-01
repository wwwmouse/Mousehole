from __future__ import annotations

from fastapi.testclient import TestClient


def _create_task(client: TestClient) -> str:
    response = client.post("/api/v1/tasks", json={"title": "skill test task"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_builtin_skills_are_seeded(client: TestClient) -> None:
    skills = client.get("/api/v1/skills")
    assert skills.status_code == 200
    names = {item["name"] for item in skills.json()}
    expected = {
        "流程沉淀",
        "文档协同撰写",
        "结构化汇报与通告",
        "长文精华提炼",
        "学术论文精读",
        "多方案对比评估",
        "会议纪要与行动项",
    }
    assert expected <= names
    assert "多文档分析" not in names
    assert "内容摘要" not in names
    assert all(
        item["is_builtin"] for item in skills.json() if item["name"] in expected
    )


def test_all_seven_builtin_skills_seeded_idempotently_and_retires_legacy(
    client: TestClient, db_session
) -> None:
    import uuid
    from app.modules.skill import registry as skill_registry
    from app.modules.skill import service as skill_service
    from app.modules.skill.models import Skill

    # Simulate an existing DB containing the retired MVP starter skills
    db_session.add(
        Skill(
            id=uuid.UUID("11111111-1111-4111-8111-111111111111"),
            code="multi_doc_analysis",
            name="多文档分析",
            description="legacy",
            system_prompt="legacy",
            instruction="legacy",
            output_type="text/markdown",
            is_builtin=True,
        )
    )
    db_session.commit()

    # Running seeding again retires legacy placeholders and adds 0 new skills.
    assert skill_service.ensure_builtin_skills(db_session) == 0

    skills = client.get("/api/v1/skills").json()
    builtins = [item for item in skills if item["is_builtin"]]
    assert len(builtins) == 7
    assert len(skill_registry.SKILLS) == 7
    assert len(skill_service.BUILTIN_IDS) == 7
    assert all(item["name"] != "多文档分析" for item in builtins)
    for item in builtins:
        assert item["description"] and item["description"].strip()
        assert item["instruction"] and item["instruction"].strip()
        assert item["system_prompt"] and item["system_prompt"].strip()


def test_create_update_and_delete_skill(client: TestClient) -> None:
    created = client.post(
        "/api/v1/skills",
        json={
            "name": "会议纪要",
            "description": "整理会议内容",
            "instruction": "输出会议纪要，包含结论与待办。",
        },
    )
    assert created.status_code == 201, created.text
    skill = created.json()
    assert skill["name"] == "会议纪要"
    assert skill["is_builtin"] is False

    duplicate = client.post(
        "/api/v1/skills",
        json={"name": "会议纪要", "instruction": "x"},
    )
    assert duplicate.status_code == 409

    updated = client.patch(
        f"/api/v1/skills/{skill['id']}",
        json={"name": "会议纪要 v2", "instruction": "输出精炼纪要。"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "会议纪要 v2"

    deleted = client.delete(f"/api/v1/skills/{skill['id']}")
    assert deleted.status_code == 204
    remaining = {item["id"] for item in client.get("/api/v1/skills").json()}
    assert skill["id"] not in remaining


def test_skill_instruction_is_optional(client: TestClient) -> None:
    created = client.post(
        "/api/v1/skills",
        json={
            "name": "纯资料 Skill",
            "description": "只提供参考资料，不规定输出结构。",
        },
    )
    assert created.status_code == 201, created.text
    skill = created.json()
    assert skill["instruction"] == ""

    # Empty instruction remains valid when editing.
    updated = client.patch(
        f"/api/v1/skills/{skill['id']}",
        json={"instruction": ""},
    )
    assert updated.status_code == 200
    assert updated.json()["instruction"] == ""

    assert client.delete(f"/api/v1/skills/{skill['id']}").status_code == 204


def test_skill_without_instruction_omits_output_section() -> None:
    from types import SimpleNamespace

    from app.modules.skill.service import ResolvedSkill, render_messages

    skill = ResolvedSkill(
        id="test",
        name="纯资料",
        system_prompt="",
        instruction="",
        output_type="text/markdown",
    )
    task = SimpleNamespace(title="任务", description=None)
    messages = render_messages(skill, task, "资料正文")
    assert "## 输出要求" not in messages[-1]["content"]
    assert "## 资料" in messages[-1]["content"]


def test_task_skill_reference_flow(client: TestClient) -> None:
    task_id = _create_task(client)
    skills = client.get("/api/v1/skills").json()
    summary = next(item for item in skills if item["name"] == "长文精华提炼")

    added = client.post(
        f"/api/v1/tasks/{task_id}/skills", json={"skill_id": summary["id"]}
    )
    assert added.status_code == 201, added.text
    assert [item["id"] for item in client.get(f"/api/v1/tasks/{task_id}/skills").json()] == [
        summary["id"]
    ]

    # idempotent
    again = client.post(
        f"/api/v1/tasks/{task_id}/skills", json={"skill_id": summary["id"]}
    )
    assert again.status_code == 201

    removed = client.delete(f"/api/v1/tasks/{task_id}/skills/{summary['id']}")
    assert removed.status_code == 204
    assert client.get(f"/api/v1/tasks/{task_id}/skills").json() == []

    # deleting a skill also removes task references
    client.post(f"/api/v1/tasks/{task_id}/skills", json={"skill_id": summary["id"]})
    assert client.delete(f"/api/v1/skills/{summary['id']}").status_code == 204
    assert client.get(f"/api/v1/tasks/{task_id}/skills").json() == []


def test_skill_file_attachment_flow(client: TestClient) -> None:
    skill = next(
        item
        for item in client.get("/api/v1/skills").json()
        if item["name"] == "文档协同撰写"
    )
    uploaded = client.post(
        "/api/v1/files",
        files={"file": ("skill-ref.md", b"# Reference\n\ntemplate", "text/markdown")},
    )
    assert uploaded.status_code == 201, uploaded.text
    file_id = uploaded.json()["id"]

    attached = client.post(
        f"/api/v1/skills/{skill['id']}/files",
        json={"file_id": file_id, "path": "templates/skill-ref.md"},
    )
    assert attached.status_code == 201, attached.text
    assert attached.json()["path"] == "templates/skill-ref.md"

    listed = client.get(f"/api/v1/skills/{skill['id']}/files")
    assert listed.status_code == 200
    assert listed.json()[0]["filename"] == "skill-ref.md"

    removed = client.delete(f"/api/v1/skills/{skill['id']}/files/{file_id}")
    assert removed.status_code == 204
    assert client.get(f"/api/v1/skills/{skill['id']}/files").json() == []
