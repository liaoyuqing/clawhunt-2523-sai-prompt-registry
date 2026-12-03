"""运行期敏感值兜底扫描。

meta.yaml 的 `redacted: true` 只是调用方的**声明**；声明可能与实际值不符（例如把本该脱敏的
变量标成真脱敏后仍塞进真实手机号 / 邮箱 / 身份证）。这里在渲染前对每个变量值再扫一次，
只返回命中的类别标签，**绝不回显命中的原值**，避免把敏感值写进异常消息或日志。
"""

from __future__ import annotations

import re

SENSITIVE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "手机号",
        re.compile(r"(?<!\d)(?:\+?86[\s-]?)?1[3-9](?:[\s.\-\u3000]?\d){9}(?!\d)"),
    ),
    (
        "邮箱",
        re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"),
    ),
    (
        "身份证号",
        re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"),
    ),
)


def scan_sensitive(text: str) -> tuple[str, ...]:
    """返回命中类别标签（去重、按模式序），不返回任何命中内容。"""
    if not isinstance(text, str) or not text:
        return ()
    hits: list[str] = []
    for label, pattern in SENSITIVE_PATTERNS:
        if pattern.search(text) and label not in hits:
            hits.append(label)
    return tuple(hits)
