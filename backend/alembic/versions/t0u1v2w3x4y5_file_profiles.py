"""knowledge pipeline: file profiles (metadata + LLM tags)

Revision ID: t0u1v2w3x4y5
Revises: s9t0u1v2w3x4
Create Date: 2026-12-01 20:35:00

知识库阶段：新增 file_profiles（文档画像）：物理属性自动提取，
doc_type/keywords/summary 由结构化输出生成并允许人工修正。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "t0u1v2w3x4y5"
down_revision: Union[str, None] = "s9t0u1v2w3x4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


DOC_TYPES = (
    "'teaching_material', 'policy', 'finance', 'contract', "
    "'report', 'notes', 'paper', 'other'"
)
META_STATUSES = "'pending', 'running', 'completed', 'failed', 'skipped'"


def upgrade() -> None:
    op.create_table(
        "file_profiles",
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("doc_type", sa.String(length=50), nullable=True),
        # 与 ORM 的 UsageJSON 对齐：PostgreSQL 上是 JSONB，SQLite 上是 JSON。
        sa.Column(
            "keywords",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=True,
        ),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("language", sa.String(length=20), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("section_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("table_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("word_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sheet_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "meta_status",
            sa.String(length=20),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("meta_model", sa.String(length=100), nullable=True),
        sa.Column("meta_error", sa.Text(), nullable=True),
        sa.Column("meta_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "user_edited",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            f"doc_type IS NULL OR doc_type IN ({DOC_TYPES})",
            name="file_profile_doc_type_valid",
        ),
        sa.CheckConstraint(
            f"meta_status IN ({META_STATUSES})",
            name="file_profile_meta_status_valid",
        ),
        sa.ForeignKeyConstraint(["file_id"], ["files.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("file_id"),
    )


def downgrade() -> None:
    op.drop_table("file_profiles")
