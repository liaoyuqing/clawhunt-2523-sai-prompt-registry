"""配置层错误类型。"""

from __future__ import annotations


class ConfigError(RuntimeError):
    """配置缺失或不合法。

    本模块不提供任何内置默认值：环境变量缺失即抛该异常，进程拒绝启动（fail-closed）。
    """
