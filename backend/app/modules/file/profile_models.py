# 模块职责：知识库文档画像（物理属性 + LLM 打标 + 人工修正），与 files 1:1。
# 约定：
# - 物理属性（页数/章节数/表格数/字符数/sheet 数）由流水线自动写入；
# - doc_type/keywords/summary 由 LLM 结构化输出生成，user_edited=true 后
#   自动打标不再覆盖人工结果；
# - meta_status=skipped 表示未配置模型，索引本身仍然成功。
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base
from app.infrastructure.database.mixins import TimestampMixin
from app.shared.db_types import UUIDType, UsageJSON
from app.shared.enums import FILE_DOC_TYPES, PROFILE_META_STATUSES

_DOC_TYPE_SQL = ", ".join(f"'{value}'" for value in FILE_DOC_TYPES)
_META_STATUS_SQL = ", ".join(f"'{value}'" for value in PROFILE_META_STATUSES)


class FileProfile(TimestampMixin, Base):
    """文档画像：一行对应一个文件，随索引流水线更新。"""

    __tablename__ = "file_profiles"
    __table_args__ = (
        CheckConstraint(
            f"doc_type IS NULL OR doc_type IN ({_DOC_TYPE_SQL})",
            name="file_profile_doc_type_valid",
        ),
        CheckConstraint(
            f"meta_status IN ({_META_STATUS_SQL})",
            name="file_profile_meta_status_valid",
        ),
    )

    file_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType,
        ForeignKey("files.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # --- LLM 打标结果（可人工修改）------------------------------------
    doc_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    keywords: Mapped[list[str] | None] = mapped_column(UsageJSON, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # --- 物理属性（自动提取，人工不可改）------------------------------
    page_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    section_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    table_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    word_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    sheet_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    # --- 打标任务状态 ---------------------------------------------------
    meta_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", server_default="pending"
    )
    meta_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    meta_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    meta_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # true 表示用户改过 doc_type/keywords/summary；自动打标不覆盖。
    user_edited: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
