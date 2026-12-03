"""提示词模板层的错误类型。"""

from __future__ import annotations


class PromptError(RuntimeError):
    """提示词层错误基类。"""


class PromptVariableError(PromptError):
    """变量白名单、必填或脱敏标记不合规。

    三条拒绝路径共用该异常：模板里出现未声明的变量槽、调用方多传了未声明变量、
    变量未标记 redacted: true 却被要求进入渲染。
    """

    def __init__(self, message: str, *, variables: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.variables = variables


class PromptMetaError(PromptError):
    """meta.yaml 缺失字段、字段类型错误或目录与元数据不一致。"""


class PromptNotFoundError(PromptError):
    """按 prompt_key / version 找不到模板，或找不到 active 版本。"""


class PromptConstraintError(PromptError):
    """模板缺少系统约束段或约束条目。"""
