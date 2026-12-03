"""在临时副本上分别人为破坏 meta 字段与约束段，演示 lint 的真实非零退出。"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT.parent
LOG = ROOT / "docs" / "checks" / "lint-failure.log"


def clone(name: str) -> Path:
    target = BASE / name
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(ROOT / "prompts" / "sai", target)
    return target


def break_meta(root: Path) -> None:
    meta = root / "intent" / "v1" / "meta.yaml"
    meta.write_text(
        meta.read_text(encoding="utf-8").replace("change_note: 首次建立意向分级模板\n", ""),
        encoding="utf-8",
    )


def break_constraint(root: Path) -> None:
    template = root / "risk" / "v1" / "v1.md"
    kept = [
        line
        for line in template.read_text(encoding="utf-8").splitlines(keepends=True)
        if not line.startswith("3. 不得输出任何金额或价格")
    ]
    template.write_text("".join(kept), encoding="utf-8")


def run_lint(root: Path) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "-m", "app.modules.sai.prompts", "lint", "--root", str(root)],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )


SCENARIOS = (
    ("删除 intent/v1/meta.yaml 的 change_note 字段", "lintdemo-meta", break_meta),
    ("删除 risk/v1/v1.md 的系统约束第 3 条", "lintdemo-constraint", break_constraint),
)


def main() -> int:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "# lint failure evidence",
        f"# recorded_at_utc: {stamp}",
        "# command: python -m app.modules.sai.prompts lint --root <broken-catalog>",
        f"# cwd: {ROOT}",
        f"# python: {sys.version.split()[0]}",
        "",
    ]
    worst = 0
    for title, dirname, mutate in SCENARIOS:
        root = clone(dirname)
        mutate(root)
        completed = run_lint(root)
        worst = max(worst, 0 if completed.returncode != 0 else 1)
        lines.append(f"=== SCENARIO: {title}")
        lines.append(f"root: {root}")
        lines.append(f"exit_code: {completed.returncode} (expect non-zero)")
        lines.append("--- stdout ---")
        lines.append(completed.stdout.rstrip() or "(empty)")
        lines.append("--- stderr ---")
        lines.append(completed.stderr.rstrip() or "(empty)")
        lines.append("")
        print(f"{title} -> exit_code={completed.returncode}")
    verdict = "LINT FAILURE DEMO OK scenarios=2 all_non_zero=true" if worst == 0 else "LINT FAILURE DEMO FAILED"
    lines.append(verdict)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(verdict)
    return worst


if __name__ == "__main__":
    raise SystemExit(main())
