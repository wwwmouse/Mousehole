# 接口职责：Global Library 文件上传/查询/内容/原始字节/删除（删除受引用保护）。

"""Global Library file API.

Contract:
  POST   /api/v1/files                    multipart upload (field: file)
  GET    /api/v1/files                    list + search
  GET    /api/v1/files/{file_id}          metadata + references
  GET    /api/v1/files/{file_id}/content  extracted text (PDF/MD/TXT)
  DELETE /api/v1/files/{file_id}          409 with references when still in use
"""

from __future__ import annotations

import uuid
from urllib.parse import quote

from fastapi import APIRouter, Query, Response, UploadFile, status

from app.api.deps import DbSession
from app.modules.file import profile_service, service
from app.modules.file.schemas import (
    FileContentRead,
    FileDetail,
    FileProfileRead,
    FileProfileUpdate,
    FileRead,
)
from app.modules.ocr import service as ocr_service
from app.modules.rag import tagging

router = APIRouter()


@router.post("", response_model=FileRead, status_code=status.HTTP_201_CREATED)
def upload_file(db: DbSession, file: UploadFile) -> FileRead:
    """Upload a PDF / Markdown / TXT file into the Global Library."""
    return service.upload_file(db, file)


@router.get("", response_model=list[FileRead])
def list_files(
    db: DbSession,
    search: str | None = None,
    file_type: str | None = None,
    status_filter: str | None = Query(default="active", alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[FileRead]:
    return service.list_files(
        db,
        search=search,
        file_type=file_type,
        status=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get("/{file_id}", response_model=FileDetail)
def get_file(file_id: uuid.UUID, db: DbSession) -> FileDetail:
    return service.get_file_detail(db, file_id)


@router.get("/{file_id}/content", response_model=FileContentRead)
def get_file_content(
    file_id: uuid.UUID,
    db: DbSession,
    max_chars: int = Query(default=20000, ge=1),
) -> FileContentRead:
    page_text = ocr_service.get_pages_text(db, file_id)
    if page_text is not None:
        file = service.get_file(db, file_id)
        truncated = len(page_text) > max_chars
        return FileContentRead(
            file=FileRead.model_validate(file),
            text=page_text[:max_chars],
            truncated=truncated,
        )
    return service.get_file_content(db, file_id, max_chars=max_chars)


@router.get("/{file_id}/profile", response_model=FileProfileRead | None)
def get_file_profile(
    file_id: uuid.UUID, db: DbSession
) -> FileProfileRead | None:
    """读取文档画像；尚未索引时返回 null（前端显示「未识别」）。"""
    service.get_file(db, file_id)
    profile = profile_service.get_profile(db, file_id)
    return (
        FileProfileRead.model_validate(profile) if profile is not None else None
    )


@router.patch("/{file_id}/profile", response_model=FileProfileRead)
def update_file_profile(
    file_id: uuid.UUID, payload: FileProfileUpdate, db: DbSession
) -> FileProfileRead:
    """人工修改类型/关键词/摘要；置 user_edited，自动打标不再覆盖。"""
    service.get_file(db, file_id)
    profile = profile_service.update_manual(db, file_id, payload)
    return FileProfileRead.model_validate(profile)


@router.post("/{file_id}/profile/refresh", response_model=FileProfileRead)
def refresh_file_profile(file_id: uuid.UUID, db: DbSession) -> FileProfileRead:
    """重新识别标签；失败显式返回（422/502），不静默保留旧值。"""
    file = service.get_file(db, file_id)
    pages = profile_service.load_pages(db, file)
    text = "\n\n".join(page_text for _, page_text in pages)
    metrics = profile_service.compute_physical(
        text, page_count=len(pages)
    )
    profile_service.record_physical(
        db, file.id, text, page_count=len(pages)
    )
    try:
        extraction = tagging.extract_tags(
            pages,
            filename=file.filename,
            file_type=file.file_type,
            physical=metrics.as_dict(),
        )
    except Exception:
        # 物理属性仍然有效，先落库再抛错，避免「失败但什么都没留下」。
        db.commit()
        raise
    profile = profile_service.apply_extracted(
        db, file.id, extraction.tags, extraction.model
    )
    db.commit()
    db.refresh(profile)
    return FileProfileRead.model_validate(profile)


@router.get("/{file_id}/raw")
def get_file_raw(file_id: uuid.UUID, db: DbSession) -> Response:
    """返回原始文件字节，供浏览器 PDF 预览等只读场景使用。"""
    file, data = service.get_file_raw(db, file_id)
    return Response(
        content=data,
        media_type=file.mime_type,
        headers={
            "Content-Disposition": (
                f"inline; filename*=UTF-8''{quote(file.filename)}"
            ),
            "Cache-Control": "private, max-age=60",
        },
    )


@router.delete("/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_file(file_id: uuid.UUID, db: DbSession) -> Response:
    service.delete_file(db, file_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
