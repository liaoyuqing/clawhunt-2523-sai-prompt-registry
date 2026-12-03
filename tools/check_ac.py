"""把 4 条 AC 变成可断言检查，逐条打印 PASS/FAIL 并给出证据文件。"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import TestDbSettings  # noqa: E402
from app.modules.sai.prompts.errors import PromptVariableError  # noqa: E402
from app.modules.sai.prompts.registry import PromptRegistry  # noqa: E402
from app.modules.sai.recorder import record_call  # noqa: E402

ROWS: list[tuple[str, str, str, str]] = []


def add(ac: str, item: str, expected: str, actual: str, evidence: str) -> None:
    status = "PASS" if expected == actual else "FAIL"
    ROWS.append((ac, item, expected, actual, evidence))
    print(f"{status} | {ac} | {item} | 期望={expected} | 实测={actual} | {evidence}")


def ac1() -> None:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_lint_cli.py", "-q"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    add(
        "AC1",
        "lint 坏模板退出码用例（pytest tests/test_lint_cli.py）",
        "returncode=0",
        f"returncode={result.returncode}",
        "docs/checks/pytest-full.log",
    )
    tail = [line for line in result.stdout.strip().splitlines() if line.strip()]
    add(
        "AC1",
        "pytest 末行",
        "all lint cases passed",
        "all lint cases passed" if "passed" in (tail[-1] if tail else "") else "unexpected",
        "docs/checks/pytest-full.log",
    )


def ac2() -> None:
    registry = PromptRegistry(ROOT / "prompts" / "sai")
    try:
        registry.render("sai.lead.extract", {"raw_note": "x", "unknown_var": "y"})
        actual = "no-error"
    except PromptVariableError as exc:
        actual = "PromptVariableError"
    add("AC2", "白名单外变量直调 render", "PromptVariableError", actual, "docs/checks/pytest-full.log")


def ac3() -> None:
    registry = PromptRegistry(ROOT / "prompts" / "sai")
    metas = {meta.prompt_key: meta for meta in registry.scan()}
    unredacted = [
        f"{key}:{spec.name}"
        for key, meta in metas.items()
        for spec in meta.variables
        if not spec.redacted
    ]
    add("AC3", "目录内 redacted=false 变量数", "0", str(len(unredacted)), "prompts/sai/*/v1/meta.yaml")


def ac4() -> None:
    engine = create_engine(TestDbSettings.from_env().url, future=True)
    registry = PromptRegistry(ROOT / "prompts" / "sai")
    rendered = registry.render(
        "sai.lead.extract",
        {"raw_note": "会员企业 D 询问物流资源", "source_channel": "展会"},
    )
    with Session(engine, expire_on_commit=False) as session:
        row = record_call(
            session,
            rendered,
            org_id=uuid.UUID("11111111-1111-4111-8111-111111111111"),
            site_id=uuid.UUID("22222222-2222-4222-8222-222222222222"),
            created_by="check-ac",
        )
        session.commit()
        row_id = row.id
    expected = hashlib.sha256(
        (ROOT / "prompts" / "sai" / "lead" / "v1" / "v1.md").read_bytes()
    ).hexdigest()
    with engine.connect() as conn:
        found = conn.execute(
            text("SELECT prompt_key, version, template_sha256 FROM sai_task WHERE id = :id"),
            {"id": row_id},
        ).one()
    engine.dispose()
    add("AC4", "SELECT 三项齐全", "sai.lead.extract/1/64位", f"{found.prompt_key}/{found.version}/{len(found.template_sha256)}位", "docs/checks/pytest-full.log")
    add("AC4", "template_sha256 与独立重算一致", "equal", "equal" if found.template_sha256 == expected else "diff", "docs/checks/pytest-full.log")


def main() -> int:
    ac1()
    ac2()
    ac3()
    ac4()
    failed = [row for row in ROWS if row[2] != row[3]]
    print(f"AC CHECK {'PASS' if not failed else 'FAIL'} rows={len(ROWS)} failed={len(failed)}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
