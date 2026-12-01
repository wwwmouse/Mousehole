# 模块职责：文档画像读写：物理属性、LLM 标签、人工修正与 meta 状态。
# 对外函数：
# - load_pages(session, file)：优先页文本，否则解析原文；返回 [(page_no, text)]。
# - compute_physical(text, *, page_count)：从 Markdown 估算物理属性。
# - record_physical(session, file_id, text, *, page_count)：写入物理属性。
# - apply_extracted(session, file_id, tags, model)：写入自动标签（尊重人工修改）。
# - update_manual(session, file_id, payload)：人工修改标签并置 user_edited。
# - mark_meta(session, file_id, status, ...)：记录打标状态 / 失败原因。
# 规则：
# - 物理属性永远由系统计算，人工不可改；
# - user_edited=True 时，自动打标不再覆盖 doc_type/keywords/summary；
# - 除 update_manual 外都以 flush 结束，由调用方统一提交事务。
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.modules.file import repository
from app.modules.file.models import File
from app.modules.file.profile_models import FileProfile
from app.modules.file.schemas import FileProfileUpdate
from app.shared.enums import FILE_DOC_TYPES
from app.shared.exceptions import UnprocessableError

_SECTION_RE = re.compile(r"^#{1,6}\s+\S", re.MULTILINE)
_TABLE_RE = re.compile(r"^\|\s*:?-{3,}", re.MULTILINE)
_SHEET_RE = re.compile(r"^##\s+Sheet:\s*\S", re.MULTILINE)

# 自动打标状态取值；skipped 表示未配置模型，不影响索引。
META_PENDING = "pending"
META_RUNNING = "running"
META_COMPLETED = "completed"
META_FAILED = "failed"
META_SKIPPED = "skipped"


@dataclass(frozen=True)
class PhysicalMetrics:
    page_count: int
    section_count: int
    table_count: int
    word_count: int
    sheet_count: int

    def as_dict(self) -> dict[str, int]:
        return {
            "页数": self.page_count,
            "章节数": self.section_count,
            "表格数": self.table_count,
            "字符数": self.word_count,
            "工作表数": self.sheet_count,
        }


def compute_physical(text: str, *, page_count: int = 1) -> PhysicalMetrics:
    """从 Markdown 文本估算物理属性；不额外解析文件。"""
    return PhysicalMetrics(
        page_count=max(0, page_count),
        section_count=len(_SECTION_RE.findall(text)),
        table_count=len(_TABLE_RE.findall(text)),
        word_count=len(text),
        sheet_count=len(_SHEET_RE.findall(text)),
    )


def load_pages(session: Session, file_row: File) -> list[tuple[int, str]]:
    """取得文件的可索引文本：优先页文本，否则按类型解析原文。"""
    from app.modules.document import service as document_service
    from app.modules.file.storage import get_storage
    from app.modules.ocr import service as ocr_service

    pages = ocr_service.list_all_pages(session, file_row.id)
    if pages:
        return [(page.page_no, page.text) for page in pages]
    data = get_storage().read(file_row.storage_key)
    text = document_service.extract_text(file_row.file_type, data)
    return [(1, text)]


def get_profile(session: Session, file_id: uuid.UUID) -> FileProfile | None:
    return repository.get_profile(session, file_id)


def get_or_create_profile(session: Session, file_id: uuid.UUID) -> FileProfile:
    profile = repository.get_profile(session, file_id)
    if profile is None:
        profile = FileProfile(file_id=file_id)
        session.add(profile)
        session.flush()
    return profile


def record_physical(
    session: Session,
    file_id: uuid.UUID,
    text: str,
    *,
    page_count: int = 1,
) -> FileProfile:
    profile = get_or_create_profile(session, file_id)
    metrics = compute_physical(text, page_count=page_count)
    profile.page_count = metrics.page_count
    profile.section_count = metrics.section_count
    profile.table_count = metrics.table_count
    profile.word_count = metrics.word_count
    profile.sheet_count = metrics.sheet_count
    session.flush()
    return profile


def apply_extracted(
    session: Session,
    file_id: uuid.UUID,
    tags,
    model: str,
) -> FileProfile:
    """写入自动标签；人工改过的字段保持不动。"""
    profile = get_or_create_profile(session, file_id)
    if not profile.user_edited:
        profile.doc_type = tags.doc_type
        profile.keywords = tags.keywords
        profile.summary = tags.summary
        profile.language = tags.language
    profile.meta_status = META_COMPLETED
    profile.meta_model = model
    profile.meta_error = None
    profile.meta_updated_at = datetime.now(timezone.utc)
    session.flush()
    return profile


def mark_meta(
    session: Session,
    file_id: uuid.UUID,
    status: str,
    *,
    error: str | None = None,
    model: str | None = None,
) -> FileProfile:
    profile = get_or_create_profile(session, file_id)
    profile.meta_status = status
    profile.meta_error = (error or "")[:4000] or None
    if model:
        profile.meta_model = model
    profile.meta_updated_at = datetime.now(timezone.utc)
    session.flush()
    return profile


def update_manual(
    session: Session,
    file_id: uuid.UUID,
    payload: FileProfileUpdate,
) -> FileProfile:
    """人工修改标签：整条接受 PATCH 字段，并置 user_edited。"""
    profile = get_or_create_profile(session, file_id)
    data = payload.model_dump(exclude_unset=True)
    if "doc_type" in data:
        value = data["doc_type"]
        if value is not None and value not in FILE_DOC_TYPES:
            raise UnprocessableError(
                "非法的文档类型",
                details={"allowed": list(FILE_DOC_TYPES)},
            )
        profile.doc_type = value
    if "keywords" in data:
        profile.keywords = data["keywords"]
    if "summary" in data:
        profile.summary = data["summary"]
    profile.user_edited = True
    profile.meta_updated_at = datetime.now(timezone.utc)
    session.commit()
    session.refresh(profile)
    return profile
