"""反向对照：故意改坏三处实现，确认对应 AC 用例真的变红，再还原。

三处改坏：
  1) lint 的约束段检查（collect_problems 里删掉 missing_constraints 循环）→ AC1 变红
  2) render 的白名单外变量判断（删掉 extra 分支）→ AC2 变红
  3) render 的 redacted 判断（删掉 unredacted 分支）→ AC3 变红

每个变异体只跑受影响的用例文件，跑完立即还原并重跑；输出全部落到 stdout。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "app" / "modules" / "sai" / "prompts" / "registry.py"

AC1_OLD = (
    "        for key in missing_constraints(text):\n"
    '            problems.append(f"CONSTRAINT {meta.template_path} 缺少约束条目 {key}")\n'
)

AC2_OLD = (
    "        if extra:\n"
    "            raise PromptVariableError(\n"
    '                f"{prompt_key} v{meta.version} 收到白名单外变量：{_join(list(extra))}",\n'
    "                variables=extra,\n"
    "            )\n"
)

AC3_OLD = (
    "        if unredacted:\n"
    "            raise PromptVariableError(\n"
    '                f"{prompt_key} v{meta.version} 变量未标记 redacted: true，拒绝渲染：{_join(list(unredacted))}",\n'
    "                variables=unredacted,\n"
    "            )\n"
)

MUTATIONS: tuple[tuple[str, str, str], ...] = (
    ("AC1 去掉约束段检查", AC1_OLD, "tests/test_lint_cli.py"),
    ("AC2 去掉白名单外变量判断", AC2_OLD, "tests/test_render.py"),
    ("AC3 去掉 redacted 判断", AC3_OLD, "tests/test_render.py"),
)


def _env() -> dict[str, str]:
    env = dict(os.environ)
    env.setdefault("PYTHONPATH", str(ROOT))
    env["PYTHONIOENCODING"] = "utf-8"
    env.setdefault("SAI_PROMPTS_ROOT", str(ROOT / "prompts" / "sai"))
    return env


def _pytest(target: str) -> int:
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", target, "-q"],
        cwd=str(ROOT),
        env=_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
    )
    tail = [line for line in completed.stdout.strip().splitlines() if line.strip()]
    print("   " + (tail[-1] if tail else "<no output>"))
    return completed.returncode


def main() -> int:
    source = REGISTRY.read_text(encoding="utf-8")
    broken = 0
    for title, old, target in MUTATIONS:
        print(f"=== MUTATION: {title} -> {target}")
        if old not in source:
            print("   SKIP：变异锚点未找到（实现已被改动）")
            broken += 1
            continue
        try:
            REGISTRY.write_text(source.replace(old, "", 1), encoding="utf-8")
            mutated = _pytest(target)
        finally:
            REGISTRY.write_text(source, encoding="utf-8")
        print(f"   mutated_exit={mutated} (expect non-zero)")
        restored = _pytest(target)
        print(f"   restored_exit={restored} (expect 0)")
        if mutated == 0 or restored != 0:
            broken += 1
    verdict = "OK" if broken == 0 else "BROKEN"
    print(f"NEGATIVE CONTROL {verdict} mutations={len(MUTATIONS)} broken={broken}")
    return 0 if broken == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
