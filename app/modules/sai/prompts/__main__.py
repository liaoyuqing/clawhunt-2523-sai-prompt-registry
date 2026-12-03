"""python -m app.modules.sai.prompts lint —— 模板目录体检。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.core.config import Settings
from app.modules.sai.prompts.registry import PromptRegistry, collect_problems


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.modules.sai.prompts")
    sub = parser.add_subparsers(dest="command", required=True)
    lint = sub.add_parser("lint", help="检查全部模板的 meta 完整性与系统约束段")
    lint.add_argument(
        "--root",
        default=None,
        help="模板根目录；缺省读环境变量 SAI_PROMPTS_ROOT",
    )
    return parser


def resolve_root(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit)
    return Settings.from_env().prompts_root


def lint(root: Path) -> int:
    problems = collect_problems(PromptRegistry(root))
    if not problems:
        print(f"LINT OK root={root}")
        return 0
    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"LINT FAILED problems={len(problems)} root={root}", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "lint":
        return lint(resolve_root(args.root))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
