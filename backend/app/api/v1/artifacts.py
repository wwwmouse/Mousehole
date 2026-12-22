# 接口职责：成果系列/版本读取、重命名、下载、删除与导出到 Library。

from __future__ import annotations

import uuid
from urllib.parse import quote

from fastapi import APIRouter, Query, Response

from app.api.deps import DbSession
from app.modules.artifact import docx_exporter, service as artifact_service
from app.modules.artifact.schemas import (
    ArtifactFromMessageCreate,
    ArtifactIndexItem,
    ArtifactRead,
    ArtifactRewriteRequest,
    ArtifactRewriteResponse,
    ArtifactSeriesDetail,
    ArtifactSeriesRead,
    ArtifactVersionCreate,
    SeriesCurrentUpdate,
    SeriesUpdate,
)
from app.modules.file.schemas import FileRead
from app.modules.task import service as task_service

router = APIRouter()


@router.get(
    "/tasks/{task_id}/artifact-series",
    response_model=list[ArtifactSeriesRead],
)
def list_series(task_id: uuid.UUID, db: DbSession) -> list[ArtifactSeriesRead]:
    task_service.get_task(db, task_id)
    return [
        ArtifactSeriesRead.model_validate(series)
        for series in artifact_service.list_task_series(db, task_id)
    ]


@router.get(
    "/projects/{project_id}/artifact-series",
    response_model=list[ArtifactSeriesRead],
)
def list_project_series(
    project_id: uuid.UUID, db: DbSession
) -> list[ArtifactSeriesRead]:
    from app.modules.project import service as project_service

    project_service.get_project(db, project_id)
    return [
        ArtifactSeriesRead.model_validate(series)
        for series in artifact_service.list_project_series(db, project_id)
    ]


@router.get(
    "/artifact-series/{series_id}", response_model=ArtifactSeriesDetail
)
def get_series(series_id: uuid.UUID, db: DbSession) -> ArtifactSeriesDetail:
    series = artifact_service.get_series(db, series_id)
    detail = ArtifactSeriesDetail.model_validate(series)
    detail.artifacts = [
        ArtifactRead.model_validate(artifact)
        for artifact in artifact_service.list_series_artifacts(db, series.id)
    ]
    return detail


@router.patch(
    "/artifact-series/{series_id}", response_model=ArtifactSeriesRead
)
def rename_series(
    series_id: uuid.UUID, payload: SeriesUpdate, db: DbSession
) -> ArtifactSeriesRead:
    series = artifact_service.get_series(db, series_id)
    # 事务由 Service 负责提交；API 只做 DTO 转换。
    updated = artifact_service.rename_series(db, series, payload.title)
    return ArtifactSeriesRead.model_validate(updated)


@router.post(
    "/tasks/{task_id}/artifacts/from-message",
    response_model=ArtifactRead,
    status_code=201,
)
def create_artifact_from_message(
    task_id: uuid.UUID, payload: ArtifactFromMessageCreate, db: DbSession
) -> ArtifactRead:
    """将指定 assistant 消息一键转存为独立版本化 Artifact（保留引用快照）。"""
    task = task_service.get_task(db, task_id)
    artifact = artifact_service.create_from_message(
        db,
        task,
        message_id=payload.message_id,
        title=payload.title,
        series_title=payload.series_title,
    )
    return ArtifactRead.model_validate(artifact)


@router.post(
    "/artifact-series/{series_id}/versions",
    response_model=ArtifactRead,
    status_code=201,
)
def create_series_version(
    series_id: uuid.UUID, payload: ArtifactVersionCreate, db: DbSession
) -> ArtifactRead:
    """手动编辑或采纳改写后追加新版本，不覆盖历史版本。"""
    series = artifact_service.get_series(db, series_id)
    artifact = artifact_service.create_manual_version(
        db,
        series,
        content=payload.content,
        title=payload.title,
        source_type=payload.source_type,
        citations=payload.citations,
    )
    return ArtifactRead.model_validate(artifact)


@router.put(
    "/artifact-series/{series_id}/current", response_model=ArtifactSeriesRead
)
def set_series_current(
    series_id: uuid.UUID, payload: SeriesCurrentUpdate, db: DbSession
) -> ArtifactSeriesRead:
    """将同系列内指定版本设为当前版本。"""
    series = artifact_service.get_series(db, series_id)
    updated = artifact_service.switch_current_artifact(db, series, payload.artifact_id)
    return ArtifactSeriesRead.model_validate(updated)


@router.post(
    "/artifacts/{artifact_id}/rewrite", response_model=ArtifactRewriteResponse
)
async def rewrite_artifact(
    artifact_id: uuid.UUID, payload: ArtifactRewriteRequest, db: DbSession
) -> ArtifactRewriteResponse:
    """针对成果选中片段生成 AI 局部改写预览（不直接落库）。"""
    artifact = artifact_service.get_artifact(db, artifact_id)
    result = await artifact_service.rewrite_artifact_selection(
        db,
        artifact,
        selected_text=payload.selected_text,
        instruction=payload.instruction,
        selection_start=payload.selection_start,
        selection_end=payload.selection_end,
    )
    return ArtifactRewriteResponse.model_validate(result)


@router.get("/artifacts", response_model=list[ArtifactIndexItem])
def list_all_artifacts(
    db: DbSession,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[ArtifactIndexItem]:
    """全局成果索引（只读，按创建时间倒序）。"""
    return [
        ArtifactIndexItem.model_validate(item)
        for item in artifact_service.list_all_artifacts(db, limit=limit, offset=offset)
    ]


@router.get("/artifacts/{artifact_id}", response_model=ArtifactRead)
def get_artifact(artifact_id: uuid.UUID, db: DbSession) -> ArtifactRead:
    return ArtifactRead.model_validate(artifact_service.get_artifact(db, artifact_id))


@router.post(
    "/artifacts/{artifact_id}/to-library",
    response_model=FileRead,
    status_code=201,
)
def export_artifact_to_library(
    artifact_id: uuid.UUID, db: DbSession
) -> FileRead:
    """Copy the artifact's Markdown into the Global Library as a normal File."""
    artifact = artifact_service.get_artifact(db, artifact_id)
    return artifact_service.export_to_library(db, artifact)


@router.get("/artifacts/{artifact_id}/export")
def export_artifact(
    artifact_id: uuid.UUID,
    db: DbSession,
    format: str = Query(default="docx", pattern="^(docx|md)$"),
):
    """零重依赖导出成果为 DOCX 或 Markdown（自动附带参考来源）。"""
    artifact = artifact_service.get_artifact(db, artifact_id)
    if format == "md":
        return download_artifact(artifact_id, db)
    content = docx_exporter.render_artifact_docx(
        artifact.title,
        artifact.content or "",
        citations=artifact.citations,
    )
    filename = f"{artifact.title}.docx"
    encoded = quote(filename)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"artifact-{artifact.version}.docx\"; "
                f"filename*=UTF-8''{encoded}"
            )
        },
    )


@router.get("/artifacts/{artifact_id}/download")
def download_artifact(artifact_id: uuid.UUID, db: DbSession):
    artifact = artifact_service.get_artifact(db, artifact_id)
    filename = f"{artifact.title}.md"
    encoded = quote(filename)
    return Response(
        content=(artifact.content or "").encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"artifact-{artifact.version}.md\"; "
                f"filename*=UTF-8''{encoded}"
            )
        },
    )


@router.delete("/artifacts/{artifact_id}", status_code=204)
def delete_artifact(artifact_id: uuid.UUID, db: DbSession) -> Response:
    artifact_service.delete_artifact(db, artifact_id)
    return Response(status_code=204)
