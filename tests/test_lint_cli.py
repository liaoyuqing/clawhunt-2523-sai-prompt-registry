"""lint 命令：干净目录 exit 0，坏模板必须非零退出并点名文件与缺失项（AC1）。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_ENV_KEYS = ("SAI_DATABASE_URL", "SAI_TEST_DATABASE_URL", "SAI_PROMPTS_ROOT")


def _run_lint_clean_env(extra: list[str] | None = None) -> subprocess.CompletedProcess[str]:
    """在完全没有 SAI_* 环境变量的子进程里跑真实 CLI。"""
    env = {k: v for k, v in os.environ.items() if k not in DB_ENV_KEYS}
    env["PYTHONPATH"] = str(PROJECT_ROOT)
    env["PYTHONIOENCODING"] = "utf-8"
    args = [sys.executable, "-m", "app.modules.sai.prompts", "lint"]
    if extra:
        args.extend(extra)
    return subprocess.run(
        args,
        cwd=str(PROJECT_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )


def test_lint_passes_on_catalog(run_lint) -> None:
    result = run_lint()
    assert result.returncode == 0, result.stdout + result.stderr
    assert "LINT OK" in result.stdout


def test_lint_fails_on_missing_change_note(run_lint, prom_root: Path) -> None:
    meta = prom_root / "intent" / "v1" / "meta.yaml"
    meta.write_text(
        meta.read_text(encoding="utf-8").replace("change_note: 首次建立意向分级模板\n", ""),
        encoding="utf-8",
    )
    result = run_lint()
    assert result.returncode != 0
    combined = result.stdout + result.stderr
    assert "intent" in combined
    assert "change_note" in combined


def test_lint_fails_on_missing_constraint_item(run_lint, prom_root: Path) -> None:
    template = prom_root / "risk" / "v1" / "v1.md"
    text = template.read_text(encoding="utf-8")
    for line in text.splitlines(keepends=True):
        if line.startswith("3. 不得输出任何金额或价格"):
            text = text.replace(line, "")
    template.write_text(text, encoding="utf-8")
    result = run_lint()
    assert result.returncode != 0
    combined = result.stdout + result.stderr
    assert "risk" in combined
    assert "no_amount" in combined


def test_lint_fails_on_undeclared_slot(run_lint, prom_root: Path) -> None:
    template = prom_root / "summary" / "v1" / "v1.md"
    template.write_text(
        template.read_text(encoding="utf-8") + "\n{{ghost_var}}\n",
        encoding="utf-8",
    )
    result = run_lint()
    assert result.returncode != 0
    combined = result.stdout + result.stderr
    assert "ghost_var" in combined


def test_lint_reports_problem_count(run_lint, prom_root: Path) -> None:
    for task in ("lead", "company"):
        meta = prom_root / task / "v1" / "meta.yaml"
        meta.write_text(
            meta.read_text(encoding="utf-8").replace("active: true", ""),
            encoding="utf-8",
        )
    result = run_lint()
    assert result.returncode != 0
    assert "problems=" in result.stderr


def test_lint_runs_without_any_database_env() -> None:
    """AC1 的入口不能依赖数据库配置：三个 SAI_* 全清空、不给 --root 也要能跑绿。"""
    result = _run_lint_clean_env()
    assert result.returncode == 0, result.stdout + result.stderr
    assert "LINT OK" in result.stdout
    assert "ConfigError" not in result.stdout + result.stderr


def test_lint_without_root_still_reports_bad_template() -> None:
    """不设任何 SAI_* 时，默认目录里的坏模板依然要被判红并点名 change_note。"""
    meta = PROJECT_ROOT / "prompts" / "sai" / "intent" / "v1" / "meta.yaml"
    original = meta.read_text(encoding="utf-8")
    try:
        meta.write_text(
            original.replace("change_note: 首次建立意向分级模板\n", ""),
            encoding="utf-8",
        )
        result = _run_lint_clean_env()
    finally:
        meta.write_text(original, encoding="utf-8")
    assert result.returncode != 0
    combined = result.stdout + result.stderr
    assert "change_note" in combined
    assert "ConfigError" not in combined
