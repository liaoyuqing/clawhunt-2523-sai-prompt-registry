"""系统约束段：五条固定限制的可检文本。"""

from __future__ import annotations

CONSTRAINT_HEADING = "## 系统约束（SYSTEM CONSTRAINTS）"

CONSTRAINT_MARKERS: tuple[tuple[str, str], ...] = (
    ("json_only", "只输出 JSON"),
    ("no_fabricated_source", "不得编造来源"),
    ("no_amount", "不得输出任何金额或价格"),
    ("no_commitment", "不得出现「已发送」「已确认签约」"),
    ("null_when_unknown", "无法判断时输出 null 并说明原因"),
)


def missing_constraints(text: str) -> list[str]:
    """返回模板文本里缺失的约束条目键名（按固定顺序）。"""
    return [key for key, marker in CONSTRAINT_MARKERS if marker not in text]


def has_heading(text: str) -> bool:
    return CONSTRAINT_HEADING in text
