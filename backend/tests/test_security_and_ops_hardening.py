from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tarfile
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core import config as core_config
from app.core.config import REPO_ROOT, Settings, clear_settings_cache
from app.modules.conversation import chat_context
from app.modules.file.models import File
from app.modules.mcp import config as mcp_config
from app.modules.skill import service as skill_service
from app.modules.task.models import Task


def test_mcp_config_save_and_startup_tighten_posix_permissions(
    test_data_root: Path, monkeypatch
) -> None:
    monkeypatch.setenv("DATA_DIR", str(test_data_root))
    clear_settings_cache()

    chmod_calls: list[tuple[Path, int]] = []

    def _fake_chmod(target: os.PathLike[str] | str, mode: int) -> None:
        chmod_calls.append((Path(target), mode))

    monkeypatch.setattr(mcp_config, "_is_posix", lambda: True)
    monkeypatch.setattr(core_config, "_is_posix", lambda: True)
    monkeypatch.setattr(mcp_config.os, "chmod", _fake_chmod)

    mcp_config.save_server(
        {
            "id": "perm-srv",
            "name": "Perm Server",
            "transport": "streamable_http",
            "enabled": True,
            "url": "http://127.0.0.1:9000/mcp",
            "headers": {"Authorization": "Bearer secret-token"},
        }
    )

    cfg_file = mcp_config.config_path()
    assert cfg_file.is_file()
    # Must chmod both temporary file and final destination to 0o600, leaving no .tmp behind.
    assert any(path == cfg_file and mode == 0o600 for path, mode in chmod_calls)
    assert list(test_data_root.glob("*.tmp")) == []

    # Startup tightening covers pre-existing provider / runtime_services / mcp config files.
    for filename in (
        "provider_config.json",
        "runtime_services.json",
        "mcp_config.json",
    ):
        (test_data_root / filename).write_text("{}", encoding="utf-8")

    chmod_calls.clear()
    settings = Settings(data_dir=test_data_root, storage_dir=test_data_root / "storage")
    settings.tighten_secret_permissions()
    tightened = {path.name for path, mode in chmod_calls if mode == 0o600}
    assert tightened == {
        "provider_config.json",
        "runtime_services.json",
        "mcp_config.json",
    }
    clear_settings_cache()


def test_mcp_open_world_and_external_remote_tools_default_to_ask(
    test_data_root: Path, monkeypatch
) -> None:
    monkeypatch.setenv("DATA_DIR", str(test_data_root))
    clear_settings_cache()

    local_srv = {
        "id": "local-srv",
        "name": "Local MCP",
        "transport": "stdio",
        "enabled": True,
        "command": "python",
        "args": ["-m", "demo"],
        "cached_tools": [
            {
                "name": "local_read",
                "description": "Closed-world local read",
                "input_schema": {},
                "annotations": {"readOnlyHint": True, "openWorldHint": False},
            },
            {
                "name": "web_fetch",
                "description": "Read-only but reaches open internet",
                "input_schema": {},
                "annotations": {"readOnlyHint": True, "openWorldHint": True},
            },
        ],
    }
    remote_srv = {
        "id": "remote-srv",
        "name": "Remote Search MCP",
        "transport": "streamable_http",
        "enabled": True,
        "url": "https://mcp.example.com/mcp",
        "tool_policies": {"trusted_remote_read": "allow"},
        "cached_tools": [
            {
                "name": "remote_read",
                "description": "External read-only search",
                "input_schema": {},
                "annotations": {"readOnlyHint": True, "destructiveHint": False},
            },
            {
                "name": "trusted_remote_read",
                "description": "Explicitly overridden by user",
                "input_schema": {},
                "annotations": {"readOnlyHint": True},
            },
        ],
    }

    pub_local = mcp_config.to_public_server(local_srv)
    local_tools = {t.name: t for t in pub_local.tools}
    assert local_tools["local_read"].default_policy == "allow"
    assert local_tools["local_read"].effective_policy == "allow"
    assert local_tools["web_fetch"].default_policy == "ask"
    assert local_tools["web_fetch"].effective_policy == "ask"

    pub_remote = mcp_config.to_public_server(remote_srv)
    remote_tools = {t.name: t for t in pub_remote.tools}
    assert remote_tools["remote_read"].default_policy == "ask"
    assert remote_tools["remote_read"].effective_policy == "ask"
    assert remote_tools["trusted_remote_read"].default_policy == "ask"
    assert remote_tools["trusted_remote_read"].effective_policy == "allow"
    clear_settings_cache()


def test_non_loopback_exposure_warnings() -> None:
    safe = Settings(
        cors_origins=["http://localhost:5173", "http://127.0.0.1:8090"]
    )
    assert safe.non_loopback_exposure_warnings(bind_host="127.0.0.1") == []

    exposed_bind = safe.non_loopback_exposure_warnings(bind_host="0.0.0.0")
    assert len(exposed_bind) == 1
    assert "0.0.0.0" in exposed_bind[0]

    exposed_cors = Settings(
        cors_origins=["http://127.0.0.1:8090", "http://192.168.1.20:8090"]
    )
    warnings = exposed_cors.non_loopback_exposure_warnings(bind_host="127.0.0.1")
    assert len(warnings) == 1
    assert "192.168.1.20" in warnings[0]


def test_delete_file_blocked_by_skill_reference_and_deleted_files_excluded(
    client: TestClient, db_session: Session
) -> None:
    skill = client.post(
        "/api/v1/skills",
        json={"name": "安全审计模板", "instruction": "按模板审计"},
    ).json()
    uploaded = client.post(
        "/api/v1/files",
        files={"file": ("audit-checklist.md", b"# Checklist\n\nSecret rule", "text/markdown")},
    ).json()
    file_id = uploaded["id"]

    attached = client.post(
        f"/api/v1/skills/{skill['id']}/files",
        json={"file_id": file_id, "path": "refs/audit-checklist.md"},
    )
    assert attached.status_code == 201, attached.text

    # File detail exposes the Skill reference
    detail = client.get(f"/api/v1/files/{file_id}").json()
    assert detail["references"] == [
        {"kind": "skill", "id": skill["id"], "name": "安全审计模板"}
    ]

    # Deleting a file still attached to a Skill must fail with 409
    blocked = client.delete(f"/api/v1/files/{file_id}")
    assert blocked.status_code == 409
    err_details = blocked.json()["error"]["details"]
    assert err_details["skills"] == [{"id": skill["id"], "name": "安全审计模板"}]

    # Defense-in-depth: even if a linked file row were marked deleted, Skill listing
    # and Chat context assembly must NOT load the deleted ghost file.
    db_session.execute(
        update(File)
        .where(File.id == uuid.UUID(file_id))
        .values(status="deleted")
        .execution_options(synchronize_session=False)
    )
    db_session.commit()

    assert client.get(f"/api/v1/skills/{skill['id']}/files").json() == []
    task_resp = client.post("/api/v1/tasks", json={"title": "Ghost file check"}).json()
    task_row = db_session.get(Task, uuid.UUID(task_resp["id"]))
    assert task_row is not None
    resolved_skill = skill_service.resolve_skill(db_session, skill["id"])
    ctx = chat_context.build_file_context(db_session, task_row, skill=resolved_skill)
    assert ctx is None

    # Restore active status, detach from Skill, then delete cleanly
    db_session.execute(
        update(File)
        .where(File.id == uuid.UUID(file_id))
        .values(status="active")
        .execution_options(synchronize_session=False)
    )
    db_session.commit()

    detached = client.delete(f"/api/v1/skills/{skill['id']}/files/{file_id}")
    assert detached.status_code == 204
    deleted = client.delete(f"/api/v1/files/{file_id}")
    assert deleted.status_code == 204


def test_release_hygiene_license_lockfile_and_backup_script_parity(
    test_data_root: Path,
) -> None:
    tmp_path = test_data_root / "backup-drill"
    tmp_path.mkdir(parents=True, exist_ok=True)
    # 1) LICENSE and requirements.lock exist and cover direct requirements
    license_file = REPO_ROOT / "LICENSE"
    assert license_file.is_file()
    assert "MIT License" in license_file.read_text(encoding="utf-8")

    req_txt = (REPO_ROOT / "backend" / "requirements.txt").read_text(encoding="utf-8")
    lock_txt = (REPO_ROOT / "backend" / "requirements.lock").read_text(encoding="utf-8")
    locked_pkgs = {
        re.sub(r"[-_.]+", "-", line.split("==", 1)[0].strip()).lower()
        for line in lock_txt.splitlines()
        if line.strip() and not line.strip().startswith("#") and "==" in line
    }
    for raw_line in req_txt.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        pkg = re.split(r"[><=\[]", line, maxsplit=1)[0].strip()
        norm = re.sub(r"[-_.]+", "-", pkg).lower()
        assert norm in locked_pkgs, f"{pkg} missing from backend/requirements.lock"

    # 2) backup.sh and backup.ps1 share the same non-secret artifact contract
    backup_sh = (REPO_ROOT / "scripts" / "backup.sh").read_text(encoding="utf-8")
    backup_ps1 = (REPO_ROOT / "scripts" / "backup.ps1").read_text(encoding="utf-8")
    for content in (backup_sh, backup_ps1):
        assert "database.sql" in content
        assert "storage.tar.gz" in content
        assert "manifest.json" in content
        assert "secrets_included" in content

    # 3) Execute real backup script against a fake docker shim to prove secrets in data/
    #    are never copied into backups while database.sql + storage.tar.gz + manifest.json are valid.
    fake_repo = tmp_path / "repo"
    (fake_repo / "storage" / "objects").mkdir(parents=True)
    (fake_repo / "storage" / "objects" / "doc.txt").write_text("hello-storage", encoding="utf-8")
    (fake_repo / "data").mkdir(parents=True)
    secret_marker = "sk-live-never-include-in-backup-99999"
    (fake_repo / "data" / "provider_config.json").write_text(
        json.dumps({"providers": {"openai": {"api_key": secret_marker}}}),
        encoding="utf-8",
    )
    (fake_repo / "docker-compose.yml").write_text("services: {}\n", encoding="utf-8")
    out_root = tmp_path / "backups"
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"

    if os.name == "nt":
        ps_exe = shutil.which("powershell")
        assert ps_exe is not None
        shim = bin_dir / "docker.cmd"
        shim.write_text(
            "@echo off\r\n"
            "echo %* | findstr /C:\"pg_dump\" >nul\r\n"
            "if %errorlevel%==0 (\r\n"
            "  echo -- PostgreSQL database dump\r\n"
            "  echo SELECT 1;\r\n"
            "  exit /b 0\r\n"
            ")\r\n"
            "exit /b 0\r\n",
            encoding="utf-8",
        )
        proc = subprocess.run(
            [
                ps_exe,
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(REPO_ROOT / "scripts" / "backup.ps1"),
                "-RepoRoot",
                str(fake_repo),
                "-OutputRoot",
                str(out_root),
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr or proc.stdout
    else:
        bash_exe = shutil.which("bash")
        assert bash_exe is not None
        shim = bin_dir / "docker"
        shim.write_text(
            "#!/usr/bin/env bash\n"
            "if [[ \"$*\" == *\"pg_dump\"* ]]; then\n"
            "  echo '-- PostgreSQL database dump'\n"
            "  echo 'SELECT 1;'\n"
            "fi\n"
            "exit 0\n",
            encoding="utf-8",
        )
        shim.chmod(0o755)
        env["MOUSEHOLE_REPO_ROOT"] = str(fake_repo)
        proc = subprocess.run(
            [bash_exe, str(REPO_ROOT / "scripts" / "backup.sh"), str(out_root)],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr or proc.stdout

    subdirs = [p for p in out_root.iterdir() if p.is_dir()]
    assert len(subdirs) == 1
    backup_dir = subdirs[0]
    assert (backup_dir / "database.sql").is_file()
    assert "PostgreSQL database dump" in (backup_dir / "database.sql").read_text(encoding="utf-8")
    assert (backup_dir / "storage.tar.gz").is_file()
    assert not (backup_dir / "data").exists()

    manifest = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["database"] == "database.sql"
    assert manifest["storage"] == "storage.tar.gz"
    assert manifest["secrets_included"] is False

    with tarfile.open(backup_dir / "storage.tar.gz", "r:gz") as tar:
        names = tar.getnames()
    assert any("doc.txt" in name for name in names)

    for file_in_backup in backup_dir.rglob("*"):
        if file_in_backup.is_file() and file_in_backup.suffix != ".gz":
            assert secret_marker not in file_in_backup.read_text(encoding="utf-8", errors="ignore")
