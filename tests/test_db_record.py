"""真 PostgreSQL 16：sai_task 落库与三项可查（AC4）。"""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.modules.sai.models import SaiTask, task_type_of
from app.modules.sai.prompts.errors import PromptVariableError
from app.modules.sai.prompts.registry import PromptRegistry
from app.modules.sai.recorder import MAX_VARIABLES_JSON_BYTES, record_call

pytestmark = pytest.mark.db

ORG = uuid.UUID("11111111-1111-4111-8111-111111111111")
SITE = uuid.UUID("22222222-2222-4222-8222-222222222222")


def _render_and_record(engine, prom_root: Path) -> SaiTask:
    registry = PromptRegistry(prom_root)
    rendered = registry.render(
        "sai.lead.extract",
        {"raw_note": "会员企业 C 询问仓储资源", "source_channel": "转介绍"},
    )
    with Session(engine, expire_on_commit=False) as session:
        row = record_call(
            session, rendered, org_id=ORG, site_id=SITE, created_by="tester-001"
        )
        session.commit()
        session.refresh(row)
        return row


def test_row_inserted_with_three_fields(clean_db, prom_root: Path) -> None:
    row = _render_and_record(clean_db, prom_root)
    with clean_db.connect() as conn:
        found = conn.execute(
            text(
                "SELECT prompt_key, version, template_sha256 FROM sai_task WHERE id = :id"
            ),
            {"id": row.id},
        ).one()
    assert found.prompt_key == "sai.lead.extract"
    assert found.version == 1
    assert len(found.template_sha256) == 64


def test_sha256_matches_independent_recompute(clean_db, prom_root: Path) -> None:
    row = _render_and_record(clean_db, prom_root)
    expected = hashlib.sha256((prom_root / "lead" / "v1" / "v1.md").read_bytes()).hexdigest()
    with clean_db.connect() as conn:
        stored = conn.execute(
            text("SELECT template_sha256 FROM sai_task WHERE id = :id"), {"id": row.id}
        ).scalar_one()
    assert stored == expected


def test_common_columns_present(clean_db, prom_root: Path) -> None:
    row = _render_and_record(clean_db, prom_root)
    with clean_db.connect() as conn:
        data = conn.execute(
            text(
                "SELECT org_id, site_id, created_by, created_at, updated_at, deleted_at "
                "FROM sai_task WHERE id = :id"
            ),
            {"id": row.id},
        ).one()
    assert data.org_id == ORG
    assert data.site_id == SITE
    assert data.created_by == "tester-001"
    assert data.created_at is not None
    assert data.updated_at is not None
    assert data.deleted_at is None


def test_task_type_and_variables_json(clean_db, prom_root: Path) -> None:
    row = _render_and_record(clean_db, prom_root)
    with Session(clean_db) as session:
        stored = session.get(SaiTask, row.id)
        assert stored is not None
        assert stored.task_type == "lead"
        assert stored.variables_json["source_channel"] == "转介绍"


def test_two_calls_are_two_rows(clean_db, prom_root: Path) -> None:
    _render_and_record(clean_db, prom_root)
    _render_and_record(clean_db, prom_root)
    with clean_db.connect() as conn:
        count = conn.execute(text("SELECT count(*) FROM sai_task")).scalar_one()
    assert count == 2


def test_query_by_prompt_key(clean_db, prom_root: Path) -> None:
    _render_and_record(clean_db, prom_root)
    with Session(clean_db) as session:
        rows = session.scalars(
            select(SaiTask).where(SaiTask.prompt_key == "sai.lead.extract")
        ).all()
    assert len(rows) == 1


def test_task_type_of_key() -> None:
    assert task_type_of("sai.followup.plan") == "followup"


def test_table_columns_from_migration(clean_db) -> None:
    with clean_db.connect() as conn:
        columns = {
            row[0]
            for row in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'sai_task'"
                )
            )
        }
    expected = {
        "id",
        "org_id",
        "site_id",
        "created_at",
        "created_by",
        "updated_at",
        "deleted_at",
        "prompt_key",
        "version",
        "template_sha256",
        "task_type",
        "variables_json",
    }
    assert expected <= columns


def test_variables_json_size_check_constraint_exists(clean_db) -> None:
    with clean_db.connect() as conn:
        clauses = [
            row[0]
            for row in conn.execute(
                text(
                    "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                    "WHERE conname = 'ck_sai_task_variables_json_size'"
                )
            )
        ]
    assert len(clauses) == 1
    assert "8192" in clauses[0]
    assert "octet_length" in clauses[0]


def test_record_call_rejects_oversized_variables(clean_db, prom_root: Path) -> None:
    """变量快照超 8KB 时拒绝写入：抛 PromptVariableError 且表内行数不变。"""
    registry = PromptRegistry(prom_root)
    big = "长" * (MAX_VARIABLES_JSON_BYTES)  # 每个汉字 3 字节，远超上限
    rendered = registry.render(
        "sai.lead.extract", {"raw_note": big, "source_channel": "转介绍"}
    )
    with clean_db.connect() as conn:
        before = conn.execute(text("SELECT count(*) FROM sai_task")).scalar_one()
    with Session(clean_db, expire_on_commit=False) as session:
        with pytest.raises(PromptVariableError) as excinfo:
            record_call(
                session, rendered, org_id=ORG, site_id=SITE, created_by="tester-002"
            )
        session.rollback()
    assert "超过上限" in str(excinfo.value)
    with clean_db.connect() as conn:
        after = conn.execute(text("SELECT count(*) FROM sai_task")).scalar_one()
    assert before == after == 0


def test_record_call_accepts_variables_within_limit(clean_db, prom_root: Path) -> None:
    """正向对照：上限内的变量正常落库。"""
    row = _render_and_record(clean_db, prom_root)
    with clean_db.connect() as conn:
        count = conn.execute(text("SELECT count(*) FROM sai_task")).scalar_one()
    assert count == 1
    assert row.variables_json["source_channel"] == "转介绍"
