from __future__ import annotations

import io
import json
import uuid
import zipfile

from fastapi.testclient import TestClient

from app.core.version import APP_VERSION
from app.modules.artifact import service as artifact_service
from app.modules.conversation import service as conversation_service
from app.modules.file import storage as storage_module
from app.modules.file.models import File, TaskFileOverride
from app.modules.task.models import Task


def test_project_export_full_archive(
    client: TestClient, db_session
) -> None:
    # 1. Create project
    proj_resp = client.post(
        "/api/v1/projects",
        json={
            "name": "Q4 战略调研 / 汇总",
            "description": "包含库文件、项目私有文件、任务对话与多版本成果。",
        },
    )
    assert proj_resp.status_code == 201, proj_resp.text
    project_id = proj_resp.json()["id"]

    # 2. Upload library file ("report.md") and link to project
    lib_upload = client.post(
        "/api/v1/files",
        files={"file": ("report.md", b"# Library Report\n\nAlpha content.", "text/markdown")},
    )
    assert lib_upload.status_code == 201, lib_upload.text
    lib_file_id = lib_upload.json()["id"]

    link_resp = client.post(
        f"/api/v1/projects/{project_id}/files",
        json={"file_id": lib_file_id},
    )
    assert link_resp.status_code == 201, link_resp.text

    # 3. Upload project-private file with colliding filename ("report.md")
    priv_upload = client.post(
        f"/api/v1/projects/{project_id}/files/upload",
        files={"file": ("report.md", b"# Private Report\n\nBeta content.", "text/markdown")},
    )
    assert priv_upload.status_code == 201, priv_upload.text
    priv_file_id = priv_upload.json()["file"]["id"]

    # 4. Upload extra library file with unsafe filename characters and include via TaskFileOverride
    extra_upload = client.post(
        "/api/v1/files",
        files={"file": ("notes.txt", b"Extra task override material.", "text/plain")},
    )
    assert extra_upload.status_code == 201, extra_upload.text
    extra_file_id = extra_upload.json()["id"]
    extra_row = db_session.get(File, uuid.UUID(extra_file_id))
    assert extra_row is not None
    extra_row.filename = "../unsafe:name?.txt"
    db_session.commit()

    # 5. Create task under project
    task_resp = client.post(
        "/api/v1/tasks",
        json={
            "project_id": project_id,
            "title": "竞品分析 / 终稿",
            "description": "整理 Q4 竞品动态并输出版本化成果",
        },
    )
    assert task_resp.status_code == 201, task_resp.text
    task_id = uuid.UUID(task_resp.json()["id"])

    db_session.add(
        TaskFileOverride(
            task_id=task_id,
            file_id=uuid.UUID(extra_file_id),
            action="include",
        )
    )
    db_session.commit()

    # 6. Populate conversation messages (including a system message that MUST be excluded)
    task = db_session.get(Task, task_id)
    assert task is not None
    conversation = conversation_service.get_or_create_conversation(db_session, task)
    conversation_service.append_message(
        db_session,
        conversation,
        role="system",
        content="INTERNAL_SYSTEM_PROMPT_DO_NOT_EXPORT sk-secret-token",
    )
    conversation_service.append_message(
        db_session,
        conversation,
        role="user",
        content="请结合两份 report.md 总结关键发现。",
    )
    msg_citation = {
        "source_id": "S1",
        "file_id": lib_file_id,
        "filename": "report.md",
        "page_no": 1,
    }
    assistant_msg = conversation_service.append_message(
        db_session,
        conversation,
        role="assistant",
        content="核心发现：Alpha 指标领先 [S1]。",
        metadata={"citations": [msg_citation]},
    )
    db_session.commit()

    # 7. Create multi-version ArtifactSeries (v1 plain, v2 with citations)
    series = artifact_service.get_or_create_series(
        db_session, task, "竞品研究报告"
    )
    v1 = artifact_service.append_artifact(
        db_session,
        series,
        title="竞品研究报告 v1",
        content="# 初稿\n\n第一版内容。",
        source_type="chat",
        source_message_id=assistant_msg.id,
        citations=None,
    )
    v2_citations = [
        {
            "source_id": "S1",
            "file_id": lib_file_id,
            "filename": "report.md",
            "page_no": 1,
            "heading_path": "第一章",
        },
        {
            "source_id": "S2",
            "file_id": priv_file_id,
            "filename": "report.md",
            "page_no": 1,
        },
    ]
    v2 = artifact_service.append_artifact(
        db_session,
        series,
        title="竞品研究报告 v2",
        content="# 修订稿\n\n第二版内容 [S1][S2]。",
        source_type="manual",
        citations=v2_citations,
    )
    db_session.commit()

    # 8. Call export endpoint
    resp = client.get(f"/api/v1/projects/{project_id}/export")
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "application/zip"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["cache-control"] == "no-store"
    assert resp.headers["content-disposition"].startswith("attachment;")
    assert resp.content.startswith(b"PK")

    with zipfile.ZipFile(io.BytesIO(resp.content), "r") as zf:
        names = zf.namelist()
        # Path traversal safety
        for name in names:
            assert ".." not in name.split("/")
            assert not name.startswith("/")
            assert "\\" not in name

        assert "manifest.json" in names
        assert "README.md" in names
        assert "citations/index.json" in names

        # Files: colliding report.md -> report.md & report-2.md, plus sanitized override file
        file_names = [n for n in names if n.startswith("files/")]
        assert "files/report.md" in file_names
        assert "files/report-2.md" in file_names
        assert len(file_names) == 3
        assert {zf.read("files/report.md"), zf.read("files/report-2.md")} == {
            b"# Library Report\n\nAlpha content.",
            b"# Private Report\n\nBeta content.",
        }

        # Manifest assertions
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        manifest_files = {item["file_id"]: item for item in manifest["files"]}
        assert (
            zf.read(manifest_files[lib_file_id]["archive_path"])
            == b"# Library Report\n\nAlpha content."
        )
        assert (
            zf.read(manifest_files[priv_file_id]["archive_path"])
            == b"# Private Report\n\nBeta content."
        )
        assert manifest_files[priv_file_id]["is_project_private"] is True
        assert manifest_files[lib_file_id]["is_project_private"] is False
        assert manifest_files[extra_file_id]["source"] == "task_override"
        assert (
            zf.read(manifest_files[extra_file_id]["archive_path"])
            == b"Extra task override material."
        )
        assert manifest["schema_version"] == "1.0"
        assert manifest["app_version"] == APP_VERSION
        assert manifest["secrets_included"] is False
        assert manifest["warnings"] == []
        assert manifest["project"]["id"] == project_id
        assert len(manifest["files"]) == 3
        assert all(item["missing_blob"] is False for item in manifest["files"])
        assert len(manifest["tasks"]) == 1
        assert manifest["tasks"][0]["message_count"] == 2  # system msg excluded
        assert len(manifest["artifacts"]) == 2

        # Conversation markdown assertions
        conv_path = manifest["tasks"][0]["conversation_path"]
        assert conv_path in names
        conv_text = zf.read(conv_path).decode("utf-8")
        assert "请结合两份 report.md 总结关键发现。" in conv_text
        assert "核心发现：Alpha 指标领先 [S1]。" in conv_text
        assert "INTERNAL_SYSTEM_PROMPT_DO_NOT_EXPORT" not in conv_text
        assert "sk-secret-token" not in conv_text

        # Multi-version artifacts + citations snapshot
        art_by_ver = {item["version"]: item for item in manifest["artifacts"]}
        assert art_by_ver[1]["artifact_id"] == str(v1.id)
        assert art_by_ver[1]["is_current"] is False
        assert art_by_ver[1]["citations_path"] is None
        assert zf.read(art_by_ver[1]["archive_path"]).decode("utf-8") == "# 初稿\n\n第一版内容。"

        assert art_by_ver[2]["artifact_id"] == str(v2.id)
        assert art_by_ver[2]["is_current"] is True
        assert art_by_ver[2]["citations_path"] is not None
        assert art_by_ver[2]["citations_path"].endswith("v2.citations.json")
        assert zf.read(art_by_ver[2]["archive_path"]).decode("utf-8") == "# 修订稿\n\n第二版内容 [S1][S2]。"
        saved_v2_cits = json.loads(
            zf.read(art_by_ver[2]["citations_path"]).decode("utf-8")
        )
        assert len(saved_v2_cits) == 2

        # Citations index
        cit_index = json.loads(zf.read("citations/index.json").decode("utf-8"))
        assert cit_index["total_citations"] == 3  # 1 message + 2 artifact v2
        assert len(cit_index["entries"]) == 3
        indexed_file_ids = {bucket["file_id"] for bucket in cit_index["by_file"]}
        assert {lib_file_id, priv_file_id} <= indexed_file_ids

        # README
        readme = zf.read("README.md").decode("utf-8")
        assert "Q4 战略调研 / 汇总" in readme
        assert "竞品研究报告" in readme
        assert "secrets_included: false" in readme


def test_project_export_handles_missing_storage_blob_explicitly(
    client: TestClient, db_session
) -> None:
    proj_resp = client.post(
        "/api/v1/projects",
        json={"name": "Missing Blob Project"},
    )
    assert proj_resp.status_code == 201
    project_id = proj_resp.json()["id"]

    upload = client.post(
        f"/api/v1/projects/{project_id}/files/upload",
        files={"file": ("lost.md", b"will vanish", "text/markdown")},
    )
    assert upload.status_code == 201
    file_id = uuid.UUID(upload.json()["file"]["id"])
    file_row = db_session.get(File, file_id)
    assert file_row is not None

    # Physically delete the blob from local storage
    storage = storage_module.get_storage()
    storage.purge(file_row.storage_key)

    resp = client.get(f"/api/v1/projects/{project_id}/export")
    assert resp.status_code == 200, resp.text
    assert resp.content.startswith(b"PK")

    with zipfile.ZipFile(io.BytesIO(resp.content), "r") as zf:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        assert len(manifest["files"]) == 1
        assert manifest["files"][0]["missing_blob"] is True
        assert manifest["files"][0]["archive_path"] is None
        assert len(manifest["warnings"]) == 1
        assert "lost.md" in manifest["warnings"][0]
        readme = zf.read("README.md").decode("utf-8")
        assert "导出警告" in readme
        assert "lost.md" in readme


def test_project_export_unknown_project_returns_404(client: TestClient) -> None:
    resp = client.get(f"/api/v1/projects/{uuid.uuid4()}/export")
    assert resp.status_code == 404
