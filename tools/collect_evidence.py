"""跑固定命令序列并把真实输出写成 docs/checks/*.log。

每条日志头部固定写 command / cwd / exit_code，末行写真实 summary，不手写任何数字。
用法（项目根目录）：python tools/collect_evidence.py --suite all
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "docs" / "checks"


SAI_ENV_KEYS = ("SAI_DATABASE_URL", "SAI_TEST_DATABASE_URL", "SAI_PROMPTS_ROOT")


@dataclass(frozen=True)
class Step:
    name: str
    log: str
    args: tuple[str, ...]
    clean_sai_env: bool = False


def _env(clean_sai_env: bool = False) -> dict[str, str]:
    env = dict(os.environ)
    if clean_sai_env:
        for key in SAI_ENV_KEYS:
            env.pop(key, None)
    else:
        env.setdefault("SAI_PROMPTS_ROOT", str(ROOT / "prompts" / "sai"))
        # 数据库连接串只从调用方环境注入（SAI_EVIDENCE_DB_URL），不落仓库
        db_url = env.get("SAI_EVIDENCE_DB_URL")
        if db_url:
            env.setdefault("SAI_DATABASE_URL", db_url)
            env.setdefault("SAI_TEST_DATABASE_URL", db_url)
    env.setdefault("PYTHONPATH", str(ROOT))
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _write(log_name: str, title: str, command: str, code: int, body: str) -> Path:
    CHECKS.mkdir(parents=True, exist_ok=True)
    path = CHECKS / log_name
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        f"# {title}",
        f"# recorded_at_utc: {stamp}",
        f"# command: {command}",
        f"# cwd: {ROOT}",
        f"# exit_code: {code}",
        f"# python: {sys.version.split()[0]}",
        "",
        body.rstrip(),
        "",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def run_step(step: Step) -> int:
    command = " ".join([sys.executable, *step.args])
    completed = subprocess.run(
        [sys.executable, *step.args],
        cwd=str(ROOT),
        env=_env(step.clean_sai_env),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=900,
    )
    body = completed.stdout
    if completed.stderr.strip():
        body = body + "\n--- stderr ---\n" + completed.stderr
    path = _write(step.log, step.name, command, completed.returncode, body)
    print(f"{step.log} exit={completed.returncode} -> {path}")
    return completed.returncode


SUITES: dict[str, tuple[Step, ...]] = {
    "nodb": (
        Step(
            "nodb subset (pytest -m \"not db\")",
            "pytest-nodb.log",
            ("-m", "pytest", "-m", "not db", "-q"),
        ),
    ),
    "full": (
        Step("full suite on PostgreSQL 16", "pytest-full.log", ("-m", "pytest", "-q")),
    ),
    "alembic": (
        Step("alembic upgrade head on a fresh empty database", "alembic-upgrade.log",
             ("tools/capture_migration.py", "--stdout-only")),
        Step("alembic current", "alembic-current.log", ("-m", "alembic", "current")),
    ),
    "lint": (
        Step(
            "catalog lint (no SAI_* env at all, no --root)",
            "lint-ok.log",
            ("-m", "app.modules.sai.prompts", "lint"),
            clean_sai_env=True,
        ),
    ),
    "negative": (
        Step("negative control (break guard, expect red, restore)", "negative-control.log",
             ("tools/negative_control.py",)),
    ),
    "ac": (
        Step("AC state table", "ac-states.log", ("tools/check_ac.py",)),
    ),
    "pg": (
        Step("real PG16 jsonb::text cast and CHECK constraint evidence",
             "pg-check-constraint.log", ("tools/pg_check_constraint.py",)),
    ),
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", default="all", choices=("all", *SUITES))
    args = parser.parse_args()
    names = list(SUITES) if args.suite == "all" else [args.suite]
    worst = 0
    for name in names:
        for step in SUITES[name]:
            worst = max(worst, run_step(step))
    return worst


if __name__ == "__main__":
    raise SystemExit(main())