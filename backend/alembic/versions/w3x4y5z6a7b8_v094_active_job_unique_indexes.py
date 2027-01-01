"""v0.9.4: add partial unique indexes for active index_jobs and ocr_jobs

Revision ID: w3x4y5z6a7b8
Revises: v2w3x4y5z6a7
Create Date: 2027-01-01 09:00:00

同一文件同时只允许存在一个 pending/running 的索引任务或 OCR 页面准备任务，
在数据库层用部分唯一索引兜底并发竞态（PostgreSQL 与 SQLite 均支持）。
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "w3x4y5z6a7b8"
down_revision: Union[str, None] = "v2w3x4y5z6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ACTIVE_WHERE = sa.text("status IN ('pending', 'running')")


def upgrade() -> None:
    op.create_index(
        "uq_index_jobs_active_file",
        "index_jobs",
        ["file_id"],
        unique=True,
        sqlite_where=_ACTIVE_WHERE,
        postgresql_where=_ACTIVE_WHERE,
    )
    op.create_index(
        "uq_ocr_jobs_active_file",
        "ocr_jobs",
        ["file_id"],
        unique=True,
        sqlite_where=_ACTIVE_WHERE,
        postgresql_where=_ACTIVE_WHERE,
    )


def downgrade() -> None:
    op.drop_index("uq_ocr_jobs_active_file", table_name="ocr_jobs")
    op.drop_index("uq_index_jobs_active_file", table_name="index_jobs")
