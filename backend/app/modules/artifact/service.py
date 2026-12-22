# 模块职责：成果系列/版本、当前版本指针、来源、删除和导出 Library。
# 对外函数：
# - attach_source_message(session, artifact_ids, message_id)：把成果来源回填到生成它的消息。
# - get_or_create_series(session, task, title)：获取/创建成果系列。
# - append_artifact(session, series, *, title, content, ...)：追加新版本，不覆盖历史。
# - rename_series / set_current_artifact：重命名系列、切换当前版本。
# - delete_artifact(session, artifact_id)：删除单个版本并移动当前指针。
# - list_task_series / list_project_series：按 Task/Project 查询系列。
# - get_series / list_series_artifacts / get_artifact：读取系列/版本。
# - export_to_library(session, artifact)：把成果 Markdown 导出为普通 Library 文件。
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.modules.artifact import repository
from app.modules.artifact.models import Artifact, ArtifactSeries
from app.modules.file import service as file_service
from app.modules.file.schemas import FileRead
from app.modules.task.models import Task
from app.shared.exceptions import (
    ConflictError,
    NotFoundError,
    ProviderError,
    UnprocessableError,
)


def attach_source_message(
    session: Session,
    artifact_ids: list[uuid.UUID],
    message_id: uuid.UUID,
) -> None:
    """把成果来源回填到生成它的 assistant message。"""
    repository.update_source_message(session, artifact_ids, message_id)


def get_or_create_series(session: Session, task: Task, title: str) -> ArtifactSeries:
    series = repository.get_series_by_title(session, task.id, title)
    if series is not None:
        return series
    return repository.create_series(session, task_id=task.id, title=title)


def append_artifact(
    session: Session,
    series: ArtifactSeries,
    *,
    title: str,
    content: str,
    content_type: str = "text/markdown",
    storage_key: str | None = None,
    source_type: str = "chat",
    source_message_id: uuid.UUID | None = None,
    citations: list[dict] | None = None,
) -> Artifact:
    """Append a new version; historical artifacts are never overwritten."""
    version = repository.next_version(session, series.id)
    artifact = repository.create_artifact(
        session,
        series_id=series.id,
        version=version,
        title=title,
        content=content,
        content_type=content_type,
        storage_key=storage_key,
        source_type=source_type,
        source_message_id=source_message_id,
        citations=citations or None,
    )
    series.current_artifact_id = artifact.id
    session.flush()
    return artifact


def create_from_message(
    session: Session,
    task: Task,
    *,
    message_id: uuid.UUID,
    title: str | None = None,
    series_title: str | None = None,
) -> Artifact:
    """将指定 assistant 消息一键转存为独立版本化 Artifact，保留服务端校验过的引用快照。"""
    from app.modules.conversation.models import Conversation, Message

    message = session.get(Message, message_id)
    if message is None:
        raise NotFoundError("消息不存在", details={"message_id": str(message_id)})
    conversation = session.get(Conversation, message.conversation_id)
    if conversation is None or conversation.task_id != task.id:
        raise UnprocessableError("该消息不属于当前任务")
    if message.role != "assistant":
        raise UnprocessableError("仅支持将助手回答转存为成果")
    content = (message.content or "").strip()
    if not content:
        raise UnprocessableError("消息内容为空，无法转存为成果")

    meta = message.message_metadata if isinstance(message.message_metadata, dict) else {}
    raw_citations = meta.get("citations")
    citations = (
        [dict(item) for item in raw_citations if isinstance(item, dict)]
        if isinstance(raw_citations, list) and raw_citations
        else None
    )
    resolved_title = (title or "").strip() or content.splitlines()[0].lstrip("# ").strip()[:60] or f"{task.title} · 对话成果"
    resolved_series_title = (series_title or "").strip() or resolved_title
    series = get_or_create_series(session, task, resolved_series_title)
    artifact = append_artifact(
        session,
        series,
        title=resolved_title,
        content=content,
        source_type="chat",
        source_message_id=message.id,
        citations=citations,
    )
    session.commit()
    session.refresh(artifact)
    return artifact


def rename_series(session: Session, series: ArtifactSeries, new_title: str) -> ArtifactSeries:
    title = new_title.strip()
    if not title:
        raise UnprocessableError("系列标题不能为空")
    existing = repository.get_series_by_title(session, series.task_id, title)
    if existing is not None and existing.id != series.id:
        raise ConflictError("同一 Task 下已存在同名成果系列", details={"title": title})
    series.title = title
    session.flush()
    session.commit()
    return series


def set_current_artifact(
    session: Session, series: ArtifactSeries, artifact_id: uuid.UUID
) -> ArtifactSeries:
    artifact = repository.get_artifact(session, artifact_id)
    if artifact is None or artifact.series_id != series.id:
        raise UnprocessableError("目标成果不属于该系列")
    series.current_artifact_id = artifact.id
    session.flush()
    return series


def delete_artifact(session: Session, artifact_id: uuid.UUID) -> None:
    """Delete one version; keep other versions and move the current pointer."""
    artifact = get_artifact(session, artifact_id)
    series = get_series(session, artifact.series_id)
    session.delete(artifact)
    session.flush()
    remaining = repository.list_artifacts(session, series.id)
    if not remaining:
        session.delete(series)
        session.flush()
        session.commit()
        return
    if series.current_artifact_id == artifact.id:
        series.current_artifact_id = remaining[0].id
    session.flush()
    session.commit()


def list_task_series(session: Session, task_id: uuid.UUID) -> list[ArtifactSeries]:
    return repository.list_series(session, task_id)


def list_project_series(session: Session, project_id: uuid.UUID) -> list[ArtifactSeries]:
    return repository.list_by_project(session, project_id)


def list_all_artifacts(
    session: Session, *, limit: int = 200, offset: int = 0
) -> list[dict]:
    return repository.list_all_artifacts(session, limit=limit, offset=offset)


def get_series(session: Session, series_id: uuid.UUID) -> ArtifactSeries:
    series = repository.get_series(session, series_id)
    if series is None:
        raise NotFoundError("成果系列不存在", details={"series_id": str(series_id)})
    return series


def list_series_artifacts(session: Session, series_id: uuid.UUID) -> list[Artifact]:
    get_series(session, series_id)
    return repository.list_artifacts(session, series_id)


def get_artifact(session: Session, artifact_id: uuid.UUID) -> Artifact:
    artifact = repository.get_artifact(session, artifact_id)
    if artifact is None:
        raise NotFoundError("成果不存在", details={"artifact_id": str(artifact_id)})
    return artifact


def export_to_library(session: Session, artifact: Artifact) -> FileRead:
    """Copy an artifact's Markdown into the Global Library as a normal File.

    The artifact remains an independent, versioned result; the exported File is
    a snapshot that can be attached to any Project/Task through the existing
    file-linking rules. The original title + version keep it recognizable.
    """
    if not artifact.content:
        raise UnprocessableError(
            "该成果没有可导出的 Markdown 内容",
            details={"artifact_id": str(artifact.id)},
        )
    filename = f"{(artifact.title or '').strip() or '成果'}.md"
    return file_service.create_global_text_file(
        session,
        filename=filename,
        content=artifact.content,
    )


def create_manual_version(
    session: Session,
    series: ArtifactSeries,
    *,
    content: str,
    title: str | None = None,
    source_type: str = "manual",
    citations: list[dict] | None = None,
) -> Artifact:
    """基于系列追加新版本（画布编辑 / AI 改写采纳），永不覆盖历史。"""
    if not content.strip():
        raise UnprocessableError("成果内容不能为空")
    resolved_title = (title or "").strip() or series.title
    inherited_citations = citations
    if inherited_citations is None and series.current_artifact_id is not None:
        current = repository.get_artifact(session, series.current_artifact_id)
        if current is not None and current.citations:
            inherited_citations = list(current.citations)
    artifact = append_artifact(
        session,
        series,
        title=resolved_title,
        content=content,
        source_type=source_type,
        citations=inherited_citations,
    )
    session.commit()
    session.refresh(artifact)
    return artifact


def switch_current_artifact(
    session: Session,
    series: ArtifactSeries,
    artifact_id: uuid.UUID,
) -> ArtifactSeries:
    """切换系列当前指向的版本。"""
    updated = set_current_artifact(session, series, artifact_id)
    session.commit()
    session.refresh(updated)
    return updated


def _locate_selection(
    content: str,
    selected_text: str,
    selection_start: int | None,
    selection_end: int | None,
) -> tuple[int, int]:
    if (
        selection_start is not None
        and selection_end is not None
        and 0 <= selection_start < selection_end <= len(content)
        and content[selection_start:selection_end] == selected_text
    ):
        return selection_start, selection_end

    normalized = selected_text
    idx = content.find(normalized)
    if idx != -1:
        return idx, idx + len(normalized)

    trimmed = selected_text.strip()
    if trimmed:
        idx = content.find(trimmed)
        if idx != -1:
            return idx, idx + len(trimmed)

    raise UnprocessableError(
        "选中内容在当前成果中未找到，请刷新后重新选择",
        details={"selected_length": len(selected_text)},
    )


async def rewrite_artifact_selection(
    session: Session,
    artifact: Artifact,
    *,
    selected_text: str,
    instruction: str,
    selection_start: int | None = None,
    selection_end: int | None = None,
) -> dict[str, str]:
    """针对成果的选中片段生成局部改写预览；仅返回结果，不直接落库。"""
    content = artifact.content or ""
    if not content.strip():
        raise UnprocessableError("当前成果内容为空，无法局部改写")
    clean_instruction = instruction.strip()
    if not clean_instruction:
        raise UnprocessableError("改写指令不能为空")

    start, end = _locate_selection(
        content, selected_text, selection_start, selection_end
    )
    exact_original = content[start:end]

    from app.modules.model import service as model_service
    from app.modules.task import service as task_service

    series = get_series(session, artifact.series_id)
    task = task_service.get_task(session, series.task_id)
    provider, model, _config = model_service.resolve_model(
        task.model_provider, task.model_name
    )

    context_before = content[max(0, start - 600) : start]
    context_after = content[end : min(len(content), end + 600)]
    system_prompt = (
        "你是一个严谨的文档编辑助手。用户会给你一份 Markdown 成果的局部上下文、"
        "其中一段被选中的原文以及一条改写指令。\n"
        "请严格按照指令仅改写「选中原文」，保持与上下文一致的 Markdown 结构、语言风格与事实口径。\n"
        "重要约束：只输出改写后的替换片段正文，不要附带开场白、解释说明，也不要在最外层额外包裹 ```markdown 代码块。"
    )
    user_prompt = (
        f"成果标题：{artifact.title}\n\n"
        f"【选中前文参考（勿重复输出）】\n{context_before or '（无）'}\n\n"
        f"【需要改写的选中原文】\n{exact_original}\n\n"
        f"【选中后文参考（勿重复输出）】\n{context_after or '（无）'}\n\n"
        f"【改写指令】\n{clean_instruction}"
    )

    result = await model_service.complete_chat(
        provider,
        model,
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=task.temperature,
        max_tokens=task.max_tokens,
    )
    rewritten = (result.get("content") or "").strip()
    if not rewritten:
        raise ProviderError(
            "模型未返回改写结果，请调整指令后重试",
            details={"provider": provider, "model": model},
        )
    merged = content[:start] + rewritten + content[end:]
    return {
        "original_text": exact_original,
        "rewritten_text": rewritten,
        "merged_content": merged,
        "provider": provider,
        "model": model,
    }
