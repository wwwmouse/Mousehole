"""v0.9.2: drop execution tables and add artifacts.citations

Revision ID: v2w3x4y5z6a7
Revises: u1v2w3x4y5z6
Create Date: 2026-12-22 20:30:00

收口为单轨流式 Chat（ADR-0022）：
- artifacts 新增可空 citations (JSON/JSONB) 快照字段；
- 将历史 source_type='execution' 归一化为 'chat'，并移除 artifacts.source_execution_id；
- 按 FK 顺序删除 execution_file_snapshots、execution_steps、executions。
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "v2w3x4y5z6a7"
down_revision: Union[str, None] = "u1v2w3x4y5z6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.add_column("artifacts", sa.Column("citations", _JSON_TYPE, nullable=True))
    op.execute("UPDATE artifacts SET source_type = 'chat' WHERE source_type = 'execution'")

    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.drop_constraint(
            op.f("fk_artifacts_source_execution_id_executions"),
            "artifacts",
            type_="foreignkey",
        )
        op.drop_index(op.f("ix_artifacts_source_execution_id"), table_name="artifacts")
        op.drop_column("artifacts", "source_execution_id")
        op.alter_column("artifacts", "source_type", server_default="chat")
    else:
        with op.batch_alter_table("artifacts") as batch_op:
            batch_op.drop_index(op.f("ix_artifacts_source_execution_id"))
            batch_op.drop_column("source_execution_id")
            batch_op.alter_column("source_type", server_default="chat")

    op.drop_index(
        op.f("ix_execution_file_snapshots_file_id"),
        table_name="execution_file_snapshots",
    )
    op.drop_index(
        op.f("ix_execution_file_snapshots_execution_id"),
        table_name="execution_file_snapshots",
    )
    op.drop_table("execution_file_snapshots")
    op.drop_index(
        op.f("ix_execution_steps_execution_id"),
        table_name="execution_steps",
    )
    op.drop_table("execution_steps")
    op.drop_index(op.f("ix_executions_task_id"), table_name="executions")
    op.drop_table("executions")


def downgrade() -> None:
    op.create_table(
        "executions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("skill_id", sa.String(length=50), nullable=True),
        sa.Column("skill_name", sa.String(length=100), nullable=True),
        sa.Column("model_provider", sa.String(length=50), nullable=True),
        sa.Column("model_name", sa.String(length=100), nullable=True),
        sa.Column("temperature", sa.Float(), nullable=True),
        sa.Column("max_tokens", sa.Integer(), nullable=True),
        sa.Column("input_summary", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(length=50), nullable=True),
        sa.Column("usage", _JSON_TYPE, nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed', 'cancelled')",
            name=op.f("ck_executions_execution_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["tasks.id"],
            name=op.f("fk_executions_task_id_tasks"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_executions")),
        sa.UniqueConstraint(
            "task_id",
            "sequence",
            name=op.f("uq_executions_execution_sequence_unique"),
        ),
    )
    op.create_index(
        op.f("ix_executions_task_id"), "executions", ["task_id"], unique=False
    )

    op.create_table(
        "execution_steps",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("execution_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("step_type", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("input_summary", sa.Text(), nullable=True),
        sa.Column("output_summary", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed', 'skipped')",
            name=op.f("ck_execution_steps_execution_step_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["execution_id"],
            ["executions.id"],
            name=op.f("fk_execution_steps_execution_id_executions"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_execution_steps")),
        sa.UniqueConstraint(
            "execution_id",
            "sequence",
            name=op.f("uq_execution_steps_execution_step_sequence_unique"),
        ),
    )
    op.create_index(
        op.f("ix_execution_steps_execution_id"),
        "execution_steps",
        ["execution_id"],
        unique=False,
    )

    op.create_table(
        "execution_file_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("execution_id", sa.Uuid(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("filename_snapshot", sa.String(length=512), nullable=False),
        sa.Column("content_hash_snapshot", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=30), nullable=False),
        sa.Column("usage_mode", sa.String(length=20), nullable=False),
        sa.Column(
            "used_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source_type IN ('project_inherited', 'task_added', 'skill_asset')",
            name=op.f("ck_execution_file_snapshots_snapshot_source_type_valid"),
        ),
        sa.CheckConstraint(
            "usage_mode IN ('direct', 'summarized')",
            name=op.f("ck_execution_file_snapshots_snapshot_usage_mode_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["execution_id"],
            ["executions.id"],
            name=op.f("fk_execution_file_snapshots_execution_id_executions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["files.id"],
            name=op.f("fk_execution_file_snapshots_file_id_files"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_execution_file_snapshots")),
        sa.UniqueConstraint(
            "execution_id",
            "file_id",
            name=op.f("uq_execution_file_snapshots_execution_file_unique"),
        ),
    )
    op.create_index(
        op.f("ix_execution_file_snapshots_execution_id"),
        "execution_file_snapshots",
        ["execution_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_execution_file_snapshots_file_id"),
        "execution_file_snapshots",
        ["file_id"],
        unique=False,
    )

    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.add_column(
            "artifacts", sa.Column("source_execution_id", sa.Uuid(), nullable=True)
        )
        op.create_foreign_key(
            op.f("fk_artifacts_source_execution_id_executions"),
            "artifacts",
            "executions",
            ["source_execution_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        op.create_index(
            op.f("ix_artifacts_source_execution_id"),
            "artifacts",
            ["source_execution_id"],
            unique=False,
        )
        op.alter_column("artifacts", "source_type", server_default="execution")
    else:
        with op.batch_alter_table("artifacts") as batch_op:
            batch_op.add_column(
                sa.Column("source_execution_id", sa.Uuid(), nullable=True)
            )
            batch_op.create_index(
                op.f("ix_artifacts_source_execution_id"),
                ["source_execution_id"],
                unique=False,
            )
            batch_op.alter_column("source_type", server_default="execution")

    op.drop_column("artifacts", "citations")
