"""knowledge pipeline: structured chunks and queued index jobs

Revision ID: s9t0u1v2w3x4
Revises: r8s9t0u1v2w3
Create Date: 2026-12-01 20:30:00

知识库阶段：为 file_chunks 增加章节/结构/人工标记，为 index_jobs 增加
阶段、页级进度与 PostgreSQL 队列（FOR UPDATE SKIP LOCKED）所需字段。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "s9t0u1v2w3x4"
down_revision: Union[str, None] = "r8s9t0u1v2w3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


BLOCK_TYPES = "'paragraph', 'list', 'table', 'code', 'math', 'table_page', 'mixed'"
CHUNK_KINDS = "'auto', 'manual', 'qa'"
JOB_STATUSES = "'pending', 'running', 'completed', 'failed', 'cancelled'"
STAGES = "'queued', 'prepare_pages', 'normalize', 'chunk', 'embed', 'tag', 'done', 'unknown'"


def upgrade() -> None:
    # --- file_chunks：结构信息与人工干预标记 -----------------------------
    op.add_column(
        "file_chunks",
        sa.Column("heading_path", sa.String(length=512), nullable=True),
    )
    op.add_column(
        "file_chunks",
        sa.Column(
            "block_type",
            sa.String(length=20),
            nullable=False,
            server_default="paragraph",
        ),
    )
    op.add_column(
        "file_chunks",
        sa.Column(
            "chunk_kind",
            sa.String(length=20),
            nullable=False,
            server_default="auto",
        ),
    )
    op.add_column(
        "file_chunks",
        sa.Column(
            "is_manual",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "file_chunks",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_check_constraint(
        op.f("ck_file_chunks_file_chunk_block_type_valid"),
        "file_chunks",
        f"block_type IN ({BLOCK_TYPES})",
    )
    op.create_check_constraint(
        op.f("ck_file_chunks_file_chunk_kind_valid"),
        "file_chunks",
        f"chunk_kind IN ({CHUNK_KINDS})",
    )
    op.create_index(
        "ix_file_chunks_file_id_kind",
        "file_chunks",
        ["file_id", "chunk_kind"],
    )

    # --- index_jobs：流水线阶段、页级进度与队列租约 -----------------------
    op.add_column(
        "index_jobs",
        sa.Column(
            "stage", sa.String(length=20), nullable=False, server_default="queued"
        ),
    )
    op.add_column(
        "index_jobs",
        sa.Column(
            "attempts", sa.Integer(), nullable=False, server_default="0"
        ),
    )
    op.add_column(
        "index_jobs",
        sa.Column(
            "max_attempts", sa.Integer(), nullable=False, server_default="3"
        ),
    )
    op.add_column(
        "index_jobs", sa.Column("locked_by", sa.String(length=64), nullable=True)
    )
    op.add_column(
        "index_jobs",
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "index_jobs",
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "index_jobs",
        sa.Column(
            "next_run_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    for name in (
        "total_chunks",
        "processed_chunks",
        "total_pages",
        "processed_pages",
        "native_pages",
        "ocr_pages",
        "failed_pages",
    ):
        if name in ("total_chunks", "processed_chunks"):
            continue
        op.add_column(
            "index_jobs",
            sa.Column(name, sa.Integer(), nullable=False, server_default="0"),
        )
    op.add_column(
        "index_jobs", sa.Column("current_page", sa.Integer(), nullable=True)
    )
    op.add_column(
        "index_jobs", sa.Column("current_route", sa.String(length=10), nullable=True)
    )
    op.add_column(
        "index_jobs",
        sa.Column(
            "cancel_requested",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "index_jobs", sa.Column("error_code", sa.String(length=50), nullable=True)
    )
    op.add_column(
        "index_jobs",
        sa.Column(
            "retryable",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.add_column(
        "index_jobs", sa.Column("retry_hint", sa.String(length=200), nullable=True)
    )

    # 旧约束只允许 pending/running/completed/failed，需要放开 cancelled。
    op.drop_constraint(
        op.f("ck_index_jobs_index_job_status_valid"),
        "index_jobs",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_index_jobs_index_job_status_valid"),
        "index_jobs",
        f"status IN ({JOB_STATUSES})",
    )
    op.create_check_constraint(
        op.f("ck_index_jobs_index_job_stage_valid"),
        "index_jobs",
        f"stage IN ({STAGES})",
    )
    op.create_index(
        "ix_index_jobs_status_next_run",
        "index_jobs",
        ["status", "next_run_at"],
    )

    # 旧任务补齐 stage：完成后 done，失败/中断为 unknown，排队中为 queued。
    op.execute("UPDATE index_jobs SET stage = 'done' WHERE status = 'completed'")
    op.execute(
        "UPDATE index_jobs SET stage = 'unknown' "
        "WHERE status IN ('failed', 'running')"
    )
    op.execute("UPDATE index_jobs SET stage = 'queued' WHERE status = 'pending'")


def downgrade() -> None:
    # 先消除掉旧约束不接受的 cancelled，再恢复原 CHECK。
    op.execute("UPDATE index_jobs SET status = 'failed' WHERE status = 'cancelled'")
    op.drop_index("ix_index_jobs_status_next_run", table_name="index_jobs")
    op.drop_constraint(
        op.f("ck_index_jobs_index_job_stage_valid"),
        "index_jobs",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_index_jobs_index_job_status_valid"),
        "index_jobs",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_index_jobs_index_job_status_valid"),
        "index_jobs",
        "status IN ('pending', 'running', 'completed', 'failed')",
    )
    for name in (
        "retry_hint",
        "retryable",
        "error_code",
        "cancel_requested",
        "current_route",
        "current_page",
        "failed_pages",
        "ocr_pages",
        "native_pages",
        "processed_pages",
        "total_pages",
        "next_run_at",
        "heartbeat_at",
        "locked_at",
        "locked_by",
        "max_attempts",
        "attempts",
        "stage",
    ):
        op.drop_column("index_jobs", name)

    op.drop_index("ix_file_chunks_file_id_kind", table_name="file_chunks")
    op.drop_constraint(
        op.f("ck_file_chunks_file_chunk_kind_valid"),
        "file_chunks",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_file_chunks_file_chunk_block_type_valid"),
        "file_chunks",
        type_="check",
    )
    for name in ("updated_at", "is_manual", "chunk_kind", "block_type", "heading_path"):
        op.drop_column("file_chunks", name)
