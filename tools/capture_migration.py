"""在全新空库上跑一次 alembic upgrade head，把真实输出写进 docs/checks/alembic-upgrade.log。

用途：已迁移过的库上 upgrade head 不会打印 Running upgrade，无法证明迁移脚本可用；
这里临时建一个空的 scratch 库（名字固定以 _test 结尾），跑完即删。
"""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "docs" / "checks"
SCRATCH_DB = "clawhunt2523_migrate_test"


def main() -> int:
    base_url = os.environ.get("SAI_EVIDENCE_DB_URL")
    if not base_url:
        print("缺少 SAI_EVIDENCE_DB_URL，拒绝运行", file=sys.stderr)
        return 2
    url = make_url(base_url)
    admin = url.set(database="postgres")
    engine = create_engine(admin, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{SCRATCH_DB}"'))
        conn.execute(text(f'CREATE DATABASE "{SCRATCH_DB}"'))
    engine.dispose()

    scratch = url.set(database=SCRATCH_DB)
    env = dict(os.environ)
    env["SAI_DATABASE_URL"] = scratch.render_as_string(hide_password=False)
    env["PYTHONPATH"] = str(ROOT)
    env["PYTHONIOENCODING"] = "utf-8"
    command = f"{sys.executable} -m alembic upgrade head"
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT, env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=300,
    )

    # 迁移后立即核对 CHECK 约束真的建出来了（证明 DDL 生效，而不只是"升级成功"）
    constraint_rows: list[str] = []
    if proc.returncode == 0:
        scratch_engine = create_engine(scratch, future=True)
        try:
            with scratch_engine.connect() as conn:
                for name, definition in conn.execute(
                    text(
                        "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint "
                        "WHERE conrelid = 'sai_task'::regclass ORDER BY conname"
                    )
                ):
                    constraint_rows.append(f"{name} :: {definition}")
                columns = conn.execute(
                    text(
                        "SELECT count(*) FROM information_schema.columns "
                        "WHERE table_name = 'sai_task'"
                    )
                ).scalar_one()
            constraint_rows.append(f"sai_task column_count :: {columns}")
        finally:
            scratch_engine.dispose()

    engine = create_engine(admin, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{SCRATCH_DB}" WITH (FORCE)'))
    engine.dispose()

    CHECKS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "# alembic upgrade head on a fresh empty database",
        f"# recorded_at_utc: {stamp}",
        f"# command: {command}",
        f"# cwd: {ROOT}",
        f"# scratch_database: {SCRATCH_DB} (created empty, dropped afterwards)",
        f"# exit_code: {proc.returncode}",
        f"# python: {sys.version.split()[0]}",
        "",
        "--- stdout ---",
        proc.stdout.strip(),
        "--- stderr ---",
        proc.stderr.strip(),
        "--- migrated constraints ---",
        *constraint_rows,
        "",
    ]
    body = "\n".join(lines[8:])  # 去掉本脚本自己的 8 行头，交由 collect_evidence 统一加头
    if "--stdout-only" in sys.argv:
        print(body)
        return 0 if proc.returncode == 0 else 1
    (CHECKS / "alembic-upgrade.log").write_text("\n".join(lines), encoding="utf-8")
    print(f"alembic-upgrade.log exit={proc.returncode} -> {CHECKS / 'alembic-upgrade.log'}")
    return 0 if proc.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
