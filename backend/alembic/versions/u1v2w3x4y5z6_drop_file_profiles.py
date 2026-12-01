"""knowledge: drop file profiles and tag stage

Revision ID: u1v2w3x4y5z6
Revises: t0u1v2w3x4y5
Create Date: 2026-12-01 22:20:00

按产品调整移除文档标签能力：删除 file_profiles，并把 index_jobs 的阶段
约束收敛为 queued → prepare_pages → normalize → chunk → embed → done。
SQLite 仅用于测试/本地，保留旧 CHECK（不再写入 tag）以免重建表。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "u1v2w3x4y5z6"
down_revision: Union[str, None] = "t0u1v2w3x4y5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


DOC_TYPES = (
    "'teaching_material', 'policy', 'finance', 'contract', "
    "'report', 'notes', 'paper', 'other'"
)
META_STATUSES = "'pending', 'running', 'completed', 'failed', 'skipped'"
STAGES_WITH_TAG = (
    "'queued', 'prepare_pages', 'normalize', 'chunk', 'embed', 'tag', "
    "'done', 'unknown'"
)
STAGES_WITHOUT_TAG = (
    "'queued', 'prepare_pages', 'normalize', 'chunk', 'embed', 'done', 'unknown'"
)
STAGE_CONSTRAINT = "ck_index_jobs_index_job_stage_valid"


def upgrade() -> None:
    # 历史任务如果停在 tag，回落到 done/embed，避免新约束失败。
    op.execute(
        "UPDATE index_jobs SET stage = 'done' "
        "WHERE stage = 'tag' AND status = 'completed'"
    )
    op.execute("UPDATE index_jobs SET stage = 'embed' WHERE stage = 'tag'")
    op.drop_table("file_profiles")

    if op.get_bind().dialect.name == "postgresql":
        op.drop_constraint(op.f(STAGE_CONSTRAINT), "index_jobs", type_="check")
        op.create_check_constraint(
            op.f(STAGE_CONSTRAINT),
            "index_jobs",
            f"stage IN ({STAGES_WITHOUT_TAG})",
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.drop_constraint(op.f(STAGE_CONSTRAINT), "index_jobs", type_="check")
        op.create_check_constraint(
            op.f(STAGE_CONSTRAINT),
            "index_jobs",
            f"stage IN ({STAGES_WITH_TAG})",
        )

    op.create_table(
        "file_profiles",
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("doc_type", sa.String(length=50), nullable=True),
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
