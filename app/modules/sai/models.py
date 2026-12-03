"""招商 AI 落库模型：sai_task（业务表统一列 + 提示词留痕列）。"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class SaiTask(Base):
    """一次提示词调用留痕。

    通用列（id/org_id/site_id/created_at/created_by/updated_at/deleted_at）按项目统一约定；
    prompt_key / version / template_sha256 / task_type / variables_json 为本单新增。
    """

    __tablename__ = "sai_task"
    __table_args__ = (
        CheckConstraint(
            "octet_length(variables_json::text) <= 8192",
            name="ck_sai_task_variables_json_size",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    org_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    prompt_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    template_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    variables_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    def __repr__(self) -> str:  # pragma: no cover - 仅调试用
        return (
            f"SaiTask(id={self.id!r}, prompt_key={self.prompt_key!r}, "
            f"version={self.version!r})"
        )


def task_type_of(prompt_key: str) -> str:
    """prompt_key 形如 sai.<task_type>.<name>，取中段作为 task_type。"""
    parts = prompt_key.split(".")
    if len(parts) < 3:
        raise ValueError(f"prompt_key 至少三段：{prompt_key}")
    return parts[1]
