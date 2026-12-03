"""在真 PostgreSQL 16 上取证：jsonb::text cast 合法、CHECK 约束确实拒大值放小值。

用 psycopg（Python 3.11 + psycopg 3）连真库执行，输出与 exit code 全部落到
docs/checks/pg-check-constraint.log。不依赖本机 psql 可执行文件。

用法（项目根目录）：python tools/pg_check_constraint.py
连接串从环境变量 SAI_EVIDENCE_DB_URL 读取（库名形如 clawhunt2523_test）。
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "docs" / "checks"
SCRATCH_DB = "clawhunt2523_pgcheck_test"


def _run_alembic(db_url: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["SAI_DATABASE_URL"] = db_url
    env["PYTHONPATH"] = str(ROOT)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )


def main() -> int:
    base = os.environ.get("SAI_EVIDENCE_DB_URL")
    if not base:
        print("缺少 SAI_EVIDENCE_DB_URL，拒绝运行", file=sys.stderr)
        return 2
    # 把 SQLAlchemy 风格连接串转成 psycopg 可用形式
    pg_base = base.replace("postgresql+psycopg://", "postgresql://")
    admin_dsn = pg_base.rsplit("/", 1)[0] + "/postgres"

    out: list[str] = []
    ok = True

    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(SCRATCH_DB)))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(SCRATCH_DB)))

    scratch_dsn = pg_base.rsplit("/", 1)[0] + "/" + SCRATCH_DB
    sample = scratch_dsn.replace("postgresql://", "postgresql+psycopg://")
    mig = _run_alembic(sample)

    with psycopg.connect(scratch_dsn) as conn:
        conn.autocommit = True
        cur = conn.cursor()

        # 1) jsonb::text cast 合法性（critic 的假设点）
        cur.execute("""SELECT octet_length(('{"a":1}'::jsonb)::text) AS n""")
        n = cur.fetchone()[0]
        out.append(f"SELECT octet_length(('{{\"a\":1}}'::jsonb)::text) -> {n}")
        if n != 8:
            ok = False

        # 2) pg_constraint 里的真实定义
        cur.execute(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conname = 'ck_sai_task_variables_json_size'"
        )
        row = cur.fetchone()
        definition = row[0] if row else "<missing>"
        out.append("pg_constraint def -> " + definition)
        if "octet_length" not in definition or "8192" not in definition:
            ok = False

        # 3) 直接对表插入：9KB 变量应被 CHECK 拒；小值应成功
        org = "11111111-1111-4111-8111-111111111111"
        big_value = "长" * 4000  # 中文每字 3 字节 → 12000 字节，超 8192
        small_value = "会员企业询问仓储资源"
        insert_sql = (
            "INSERT INTO sai_task (org_id, site_id, created_by, prompt_key, version, "
            "template_sha256, task_type, variables_json) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)"
        )
        import json as _json

        big_payload = _json.dumps({"raw_note": big_value}, ensure_ascii=False)
        small_payload = _json.dumps({"raw_note": small_value}, ensure_ascii=False)
        site = "22222222-2222-4222-8222-222222222222"

        big_exit = 0
        try:
            cur.execute(
                insert_sql,
                (org, site, "pgcheck", "sai.lead.extract", 1, "0" * 64, "lead", big_payload),
            )
        except psycopg.errors.CheckViolation as exc:
            big_exit = 1
            out.append(f"INSERT 9KB variables -> rejected (exit=1): {type(exc).__name__} {exc.diag.constraint_name}")
        else:
            out.append("INSERT 9KB variables -> UNEXPECTEDLY ACCEPTED")
            ok = False

        small_exit = 0
        try:
            cur.execute(
                insert_sql,
                (org, site, "pgcheck", "sai.lead.extract", 1, "0" * 64, "lead", small_payload),
            )
            cur.execute("SELECT count(*) FROM sai_task")
            cnt = cur.fetchone()[0]
            out.append(f"INSERT small variables -> ok (status=INSERT 0 1), rows={cnt}")
        except psycopg.Error as exc:
            small_exit = 1
            out.append(f"INSERT small variables -> FAILED: {exc}")
            ok = False

    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(SCRATCH_DB)))

    CHECKS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "# real PostgreSQL 16 evidence: jsonb::text cast + CHECK constraint (via psycopg)",
        f"# recorded_at_utc: {stamp}",
        "# command: python tools/pg_check_constraint.py",
        f"# cwd: {ROOT}",
        f"# driver: psycopg {psycopg.__version__} (python {sys.version.split()[0]})",
        f"# scratch_database: {SCRATCH_DB} (created empty, migrated with alembic upgrade head, dropped afterwards)",
        f"# alembic_exit_code: {mig.returncode}",
        f"# exit_code: {0 if ok else 1}",
        "",
        *out,
        "",
        "VERDICT " + ("OK" if ok else "FAILED"),
        "",
    ]
    path = CHECKS / "pg-check-constraint.log"
    path.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(out))
    print("VERDICT", "OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
