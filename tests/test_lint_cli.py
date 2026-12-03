"""lint 命令：干净目录 exit 0，坏模板必须非零退出并点名文件与缺失项（AC1）。"""

from __future__ import annotations

from pathlib import Path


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
