"""建立 sai_task 表（招商 AI 提示词调用留痕）。

Revision ID: 0001_create_sai_task
Revises:
Create Date: 2026-12-03
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_create_sai_task"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # gen_random_uuid() is built into PostgreSQL 13+ core; no extension is required here.
    op.create_table(
        "sai_task",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("prompt_key", sa.String(length=128), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("template_sha256", sa.String(length=64), nullable=False),
        sa.Column("task_type", sa.String(length=64), nullable=False),
        sa.Column(
            "variables_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        # 库层第二道闸：变量快照序列化后不得超过 8192 字节（应用层亦有同值校验）
        sa.CheckConstraint(
            "octet_length(variables_json::text) <= 8192",
            name="ck_sai_task_variables_json_size",
        ),
    )
    op.create_index("ix_sai_task_prompt_key", "sai_task", ["prompt_key"])
    op.create_index("ix_sai_task_task_type", "sai_task", ["task_type"])
    op.create_index("ix_sai_task_created_at", "sai_task", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_sai_task_created_at", table_name="sai_task")
    op.drop_index("ix_sai_task_task_type", table_name="sai_task")
    op.drop_index("ix_sai_task_prompt_key", table_name="sai_task")
    op.drop_table("sai_task")
