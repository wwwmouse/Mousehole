# 模块职责：将整个 Project 导出为便携只读 ZIP 归档（原始文件、对话记录、全部历史成果版本与引用索引）。
# 对外函数：
# - export_project_zip(session, project_id) -> tuple[str, bytes]
# 安全边界：仅打包项目业务数据，绝不包含 API Key、Provider/MCP 配置或系统提示原文；严格清洗归档路径防遍历。

from __future__ import annotations

import io
import json
import re
import uuid
import zipfile
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.version import APP_VERSION
from app.modules.artifact.models import Artifact, ArtifactSeries
from app.modules.conversation.models import Conversation, Message
from app.modules.file import storage as storage_module
from app.modules.file.models import File, ProjectFile, TaskFileOverride
from app.modules.project.models import Project
from app.modules.task.models import Task
from app.shared.exceptions import StorageError

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_FORBIDDEN_RE = re.compile(r'[<>:"/\\|?*]')
_WHITESPACE_RE = re.compile(r"\s+")
_DOTS_RE = re.compile(r"\.{2,}")

_ROLE_LABELS = {
    "user": "用户",
    "assistant": "助手",
    "tool": "工具",
}


def _iso(stamp: datetime | None) -> str | None:
    if stamp is None:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    else:
        stamp = stamp.astimezone(timezone.utc)
    return stamp.isoformat().replace("+00:00", "Z")


def _safe_segment(raw: str | None, fallback: str = "item", *, max_len: int = 80) -> str:
    """Sanitize a single path segment for cross-platform ZIP safety."""
    text = _CONTROL_RE.sub("", raw or "")
    text = _FORBIDDEN_RE.sub("_", text)
    text = _DOTS_RE.sub("_", text)
    text = _WHITESPACE_RE.sub(" ", text).strip(" ._")
    if not text or text in (".", ".."):
        return fallback
    return text[:max_len].strip(" .") or fallback


def _safe_filename(raw: str | None, fallback: str = "file") -> tuple[str, str]:
    """Sanitize a filename into (stem, ext) while preserving safe extensions."""
    text = _CONTROL_RE.sub("", raw or "")
    text = _FORBIDDEN_RE.sub("_", text)
    text = _DOTS_RE.sub("_", text)
    text = _WHITESPACE_RE.sub(" ", text).strip(" ")
    if not text:
        return fallback, ""
    if "." in text and not text.startswith("."):
        raw_stem, raw_ext = text.rsplit(".", 1)
        stem = raw_stem.strip(" ._")[:80] or fallback
        ext = re.sub(r"[^A-Za-z0-9_-]", "", raw_ext)[:16]
        return stem, (f".{ext}" if ext else "")
    stem = text.strip(" ._")[:80] or fallback
    return stem, ""


def _dedupe_filename(stem: str, ext: str, used: set[str]) -> str:
    candidate = f"{stem}{ext}"
    if candidate.casefold() not in used:
        used.add(candidate.casefold())
        return candidate
    counter = 2
    while True:
        candidate = f"{stem}-{counter}{ext}"
        if candidate.casefold() not in used:
            used.add(candidate.casefold())
            return candidate
        counter += 1


def _dedupe_segment(segment: str, used: set[str]) -> str:
    if segment.casefold() not in used:
        used.add(segment.casefold())
        return segment
    counter = 2
    while True:
        candidate = f"{segment}-{counter}"
        if candidate.casefold() not in used:
            used.add(candidate.casefold())
            return candidate
        counter += 1


def _format_citation_line(item: dict) -> str:
    source_id = item.get("source_id")
    prefix = f"[{source_id}] " if source_id else ""
    filename = str(item.get("filename") or item.get("file_id") or "未知来源")
    parts: list[str] = [filename]
    if item.get("heading_path"):
        parts.append(str(item["heading_path"]))
    if item.get("page_no") is not None:
        parts.append(f"p.{item['page_no']}")
    return f"- {prefix}{' · '.join(parts)}"


def _render_conversation_md(
    task: Task,
    messages: list[Message],
) -> str:
    lines: list[str] = [
        f"# {task.title}",
        "",
        f"- Task ID: `{task.id}`",
        f"- 状态: `{task.status}`",
        f"- 创建时间 (UTC): `{_iso(task.created_at) or ''}`",
    ]
    if task.description and task.description.strip():
        lines.extend(["", "## 任务说明", "", task.description.strip()])

    visible = [msg for msg in messages if msg.role != "system"]
    lines.extend(["", "## 对话记录", ""])
    if not visible:
        lines.append("（该任务暂无对话记录）")
        return "\n".join(lines) + "\n"

    for msg in visible:
        role_label = _ROLE_LABELS.get(msg.role, msg.role)
        stamp = _iso(msg.created_at) or ""
        lines.append(f"### {role_label} (#{msg.sequence} · {stamp})")
        lines.append("")
        lines.append(msg.content or "")
        meta = (
            msg.message_metadata
            if isinstance(msg.message_metadata, dict)
            else {}
        )
        raw_citations = meta.get("citations")
        if isinstance(raw_citations, list) and raw_citations:
            valid_citations = [
                item for item in raw_citations if isinstance(item, dict)
            ]
            if valid_citations:
                lines.append("")
                lines.append("#### 引用来源")
                lines.append("")
                for item in valid_citations:
                    lines.append(_format_citation_line(item))
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _render_readme_md(
    *,
    project: Project,
    exported_at: str,
    file_entries: list[dict],
    task_entries: list[dict],
    artifact_entries: list[dict],
    citation_count: int,
    warnings: list[str],
) -> str:
    lines: list[str] = [
        f"# {project.name} — 项目导出归档",
        "",
        f"- 项目 ID: `{project.id}`",
        f"- 项目状态: `{project.status}`",
        f"- 导出时间 (UTC): `{exported_at}`",
        f"- mousehole 版本: `{APP_VERSION}`",
        f"- 文件数: `{len(file_entries)}` · 任务数: `{len(task_entries)}` · 成果版本数: `{len(artifact_entries)}` · 引用记录数: `{citation_count}`",
        "- 安全说明: 本归档不包含任何 API Key、Provider/MCP 凭证或系统提示词原文（`secrets_included: false`）。",
    ]
    if project.description and project.description.strip():
        lines.extend(["", "## 项目简介", "", project.description.strip()])

    if warnings:
        lines.extend(["", "## 导出警告", ""])
        for warning in warnings:
            lines.append(f"- {warning}")

    lines.extend(
        [
            "",
            "## 目录结构",
            "",
            "- `manifest.json`：完整结构化清单（Schema 1.0）",
            "- `citations/index.json`：按文件聚合的跨任务与跨成果引用索引",
            "- `files/`：项目关联的原始资料文件",
            "- `tasks/<NN>-<任务标题>/conversation.md`：任务对话记录（Markdown）",
            "- `tasks/<NN>-<任务标题>/artifacts/<成果系列>/v<N>.md`：各成果系列的全部历史版本与引用快照",
        ]
    )

    lines.extend(["", "## 资料清单", ""])
    if not file_entries:
        lines.append("（无关联资料）")
    else:
        lines.append("| 文件名 | 类型 | 大小 (bytes) | 归档路径 | 状态 |")
        lines.append("| --- | --- | ---: | --- | --- |")
        for entry in file_entries:
            status = "缺失原始文件" if entry["missing_blob"] else "已打包"
            archive_path = entry["archive_path"] or "—"
            lines.append(
                f"| {entry['filename']} | {entry['file_type']} | {entry['size']} | `{archive_path}` | {status} |"
            )

    lines.extend(["", "## 任务与成果版本", ""])
    if not task_entries:
        lines.append("（该项目下暂无任务）")
    else:
        artifacts_by_task: dict[str, list[dict]] = {}
        for art in artifact_entries:
            artifacts_by_task.setdefault(art["task_id"], []).append(art)
        for task in task_entries:
            lines.append(
                f"### {task['title']}（`{task['status']}` · {task['message_count']} 条消息）"
            )
            lines.append("")
            lines.append(f"- 对话记录：`{task['conversation_path']}`")
            task_arts = artifacts_by_task.get(task["task_id"], [])
            if not task_arts:
                lines.append("- 成果：无")
            else:
                for art in task_arts:
                    current_mark = "（当前版本）" if art["is_current"] else ""
                    lines.append(
                        f"- 成果 `{art['series_title']}` v{art['version']}{current_mark}：`{art['archive_path']}`"
                    )
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _collect_project_files(
    session: Session,
    project_id: uuid.UUID,
    task_ids: list[uuid.UUID],
) -> list[tuple[File, str]]:
    """Collect active project files plus non-temporary task include overrides."""
    collected: list[tuple[File, str]] = []
    seen: set[uuid.UUID] = set()

    project_rows = session.execute(
        select(ProjectFile, File)
        .join(File, File.id == ProjectFile.file_id)
        .where(
            ProjectFile.project_id == project_id,
            File.status == "active",
        )
        .order_by(ProjectFile.added_at.asc(), File.id.asc())
    ).all()
    for _link, file_row in project_rows:
        if file_row.id not in seen:
            seen.add(file_row.id)
            collected.append((file_row, "project"))

    if task_ids:
        override_rows = session.execute(
            select(TaskFileOverride, File)
            .join(File, File.id == TaskFileOverride.file_id)
            .where(
                TaskFileOverride.task_id.in_(task_ids),
                TaskFileOverride.action == "include",
                File.status == "active",
                File.is_temporary.is_(False),
            )
            .order_by(TaskFileOverride.created_at.asc(), File.id.asc())
        ).all()
        for _override, file_row in override_rows:
            if file_row.id not in seen:
                seen.add(file_row.id)
                collected.append((file_row, "task_override"))

    return collected


def export_project_zip(
    session: Session, project_id: uuid.UUID
) -> tuple[str, bytes]:
    """Build an in-memory portable ZIP archive for the entire project."""
    from app.modules.project import service as project_service

    project = project_service.get_project(session, project_id)
    exported_at = _iso(datetime.now(timezone.utc)) or ""
    storage = storage_module.get_storage()

    tasks = list(
        session.scalars(
            select(Task)
            .where(Task.project_id == project.id)
            .order_by(Task.created_at.asc(), Task.id.asc())
        )
    )
    task_ids = [task.id for task in tasks]
    project_files = _collect_project_files(session, project.id, task_ids)

    warnings: list[str] = []
    file_entries: list[dict] = []
    file_archive_paths: dict[str, str | None] = {}
    task_entries: list[dict] = []
    artifact_entries: list[dict] = []
    citation_entries: list[dict] = []
    citations_by_file: dict[str, dict] = {}

    def _register_citation(
        raw: dict,
        *,
        kind: str,
        task: Task,
        archive_path: str,
        message_id: uuid.UUID | None = None,
        series: ArtifactSeries | None = None,
        artifact: Artifact | None = None,
    ) -> None:
        fid = str(raw.get("file_id") or "")
        filename = str(raw.get("filename") or fid or "unknown")
        group_key = fid or f"name:{filename.casefold()}"
        ref: dict = {
            "kind": kind,
            "file_id": fid or None,
            "filename": filename,
            "task_id": str(task.id),
            "task_title": task.title,
            "archive_path": archive_path,
        }
        if message_id is not None:
            ref["message_id"] = str(message_id)
        if series is not None:
            ref["series_id"] = str(series.id)
            ref["series_title"] = series.title
        if artifact is not None:
            ref["artifact_id"] = str(artifact.id)
            ref["artifact_version"] = artifact.version
        if raw.get("source_id"):
            ref["source_id"] = str(raw["source_id"])
        if raw.get("page_no") is not None:
            ref["page_no"] = int(raw["page_no"])
        if raw.get("heading_path"):
            ref["heading_path"] = str(raw["heading_path"])
        if raw.get("chunk_id"):
            ref["chunk_id"] = str(raw["chunk_id"])

        citation_entries.append(ref)
        bucket = citations_by_file.get(group_key)
        if bucket is None:
            bucket = {
                "file_id": fid or None,
                "filename": filename,
                "archive_path": file_archive_paths.get(fid),
                "references": [],
            }
            citations_by_file[group_key] = bucket
        bucket["references"].append(ref)

    buffer = io.BytesIO()
    with zipfile.ZipFile(
        buffer, mode="w", compression=zipfile.ZIP_DEFLATED
    ) as archive:
        used_filenames: set[str] = set()
        for file_row, source in project_files:
            stem, ext = _safe_filename(file_row.filename, fallback="file")
            unique_name = _dedupe_filename(stem, ext, used_filenames)
            archive_path = f"files/{unique_name}"
            missing_blob = False
            try:
                blob = storage.read(file_row.storage_key)
            except (FileNotFoundError, OSError, StorageError) as exc:
                missing_blob = True
                archive_path = None
                warnings.append(
                    f"原始文件缺失，未能打包：{file_row.filename} "
                    f"(file_id={file_row.id}, error={exc.__class__.__name__})"
                )
            else:
                archive.writestr(archive_path, blob)

            file_archive_paths[str(file_row.id)] = archive_path
            file_entries.append(
                {
                    "file_id": str(file_row.id),
                    "filename": file_row.filename,
                    "file_type": file_row.file_type,
                    "mime_type": file_row.mime_type,
                    "size": file_row.size,
                    "content_hash": file_row.content_hash,
                    "source": source,
                    "is_project_private": bool(
                        file_row.owner_project_id == project.id
                    ),
                    "archive_path": archive_path,
                    "missing_blob": missing_blob,
                }
            )

        used_task_dirs: set[str] = set()
        for idx, task in enumerate(tasks, start=1):
            base_task_dir = f"{idx:02d}-{_safe_segment(task.title, fallback='task')}"
            task_dir = _dedupe_segment(base_task_dir, used_task_dirs)
            conv_path = f"tasks/{task_dir}/conversation.md"

            conversation = session.scalars(
                select(Conversation).where(Conversation.task_id == task.id)
            ).first()
            messages: list[Message] = []
            if conversation is not None:
                messages = list(
                    session.scalars(
                        select(Message)
                        .where(Message.conversation_id == conversation.id)
                        .order_by(Message.sequence.asc())
                    )
                )

            conv_md = _render_conversation_md(task, messages)
            archive.writestr(conv_path, conv_md.encode("utf-8"))

            visible_messages = [m for m in messages if m.role != "system"]
            for msg in visible_messages:
                meta = (
                    msg.message_metadata
                    if isinstance(msg.message_metadata, dict)
                    else {}
                )
                raw_citations = meta.get("citations")
                if isinstance(raw_citations, list):
                    for item in raw_citations:
                        if isinstance(item, dict):
                            _register_citation(
                                item,
                                kind="message",
                                task=task,
                                archive_path=conv_path,
                                message_id=msg.id,
                            )

            series_list = list(
                session.scalars(
                    select(ArtifactSeries)
                    .where(ArtifactSeries.task_id == task.id)
                    .order_by(
                        ArtifactSeries.created_at.asc(),
                        ArtifactSeries.id.asc(),
                    )
                )
            )
            used_series_dirs: set[str] = set()
            for series in series_list:
                series_dir = _dedupe_segment(
                    _safe_segment(series.title, fallback="artifact"),
                    used_series_dirs,
                )
                versions = list(
                    session.scalars(
                        select(Artifact)
                        .where(Artifact.series_id == series.id)
                        .order_by(Artifact.version.asc())
                    )
                )
                for art in versions:
                    art_path = (
                        f"tasks/{task_dir}/artifacts/{series_dir}/v{art.version}.md"
                    )
                    archive.writestr(
                        art_path, (art.content or "").encode("utf-8")
                    )

                    citations_path: str | None = None
                    valid_art_citations: list[dict] = []
                    if isinstance(art.citations, list) and art.citations:
                        valid_art_citations = [
                            item
                            for item in art.citations
                            if isinstance(item, dict)
                        ]
                    if valid_art_citations:
                        citations_path = (
                            f"tasks/{task_dir}/artifacts/{series_dir}/"
                            f"v{art.version}.citations.json"
                        )
                        archive.writestr(
                            citations_path,
                            json.dumps(
                                valid_art_citations,
                                ensure_ascii=False,
                                indent=2,
                            ).encode("utf-8"),
                        )
                        for item in valid_art_citations:
                            _register_citation(
                                item,
                                kind="artifact",
                                task=task,
                                archive_path=art_path,
                                series=series,
                                artifact=art,
                            )

                    artifact_entries.append(
                        {
                            "artifact_id": str(art.id),
                            "series_id": str(series.id),
                            "series_title": series.title,
                            "task_id": str(task.id),
                            "version": art.version,
                            "is_current": bool(
                                series.current_artifact_id == art.id
                            ),
                            "title": art.title,
                            "content_type": art.content_type,
                            "source_type": art.source_type,
                            "source_message_id": (
                                str(art.source_message_id)
                                if art.source_message_id
                                else None
                            ),
                            "created_at": _iso(art.created_at),
                            "archive_path": art_path,
                            "citations_path": citations_path,
                            "citation_count": len(valid_art_citations),
                        }
                    )

            task_entries.append(
                {
                    "task_id": str(task.id),
                    "title": task.title,
                    "description": task.description,
                    "status": task.status,
                    "created_at": _iso(task.created_at),
                    "updated_at": _iso(task.updated_at),
                    "message_count": len(visible_messages),
                    "conversation_path": conv_path,
                    "artifact_series_count": len(series_list),
                }
            )

        citations_payload = {
            "total_citations": len(citation_entries),
            "by_file": list(citations_by_file.values()),
            "entries": citation_entries,
        }
        archive.writestr(
            "citations/index.json",
            json.dumps(citations_payload, ensure_ascii=False, indent=2).encode(
                "utf-8"
            ),
        )

        manifest = {
            "schema_version": "1.0",
            "app_version": APP_VERSION,
            "exported_at": exported_at,
            "project": {
                "id": str(project.id),
                "name": project.name,
                "description": project.description,
                "status": project.status,
                "created_at": _iso(project.created_at),
                "updated_at": _iso(project.updated_at),
            },
            "files": file_entries,
            "tasks": task_entries,
            "artifacts": artifact_entries,
            "citations_index": {
                "path": "citations/index.json",
                "total_citations": len(citation_entries),
                "referenced_files": len(citations_by_file),
            },
            "warnings": warnings,
            "secrets_included": False,
        }
        archive.writestr(
            "manifest.json",
            json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
        )

        readme = _render_readme_md(
            project=project,
            exported_at=exported_at,
            file_entries=file_entries,
            task_entries=task_entries,
            artifact_entries=artifact_entries,
            citation_count=len(citation_entries),
            warnings=warnings,
        )
        archive.writestr("README.md", readme.encode("utf-8"))

    download_name = f"{_safe_segment(project.name, fallback='project')}-export.zip"
    return download_name, buffer.getvalue()
