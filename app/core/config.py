"""环境变量配置。所有配置项必填，缺失即 ConfigError。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from sqlalchemy.engine import make_url

from app.core.errors import ConfigError

REQUIRED_DB_ENV = "SAI_DATABASE_URL"
PROMPTS_ROOT_ENV = "SAI_PROMPTS_ROOT"
REQUIRED_PROMPTS_ENV = PROMPTS_ROOT_ENV          # 兼容旧调用点的别名
REQUIRED_TEST_DB_ENV = "SAI_TEST_DATABASE_URL"


def _read(source: Mapping[str, str], key: str) -> str:
    value = source.get(key)
    if value is None or not str(value).strip():
        raise ConfigError(
            f"缺少必填环境变量 {key}；本服务不提供内置默认值，缺失即拒绝启动"
        )
    return str(value).strip()


def _require_postgres(url: str, key: str) -> str:
    if not url.startswith("postgresql+"):
        raise ConfigError(f"{key} 必须使用 postgresql+ 方言（PostgreSQL 16），当前值不是）")
    return url


def prompts_root_from_env(source: Mapping[str, str] | None = None) -> Path:
    """只解析模板根目录，不触碰任何数据库配置。

    优先级：调用方显式传入的路径 > 环境变量 SAI_PROMPTS_ROOT > 仓库内 prompts/sai。
    lint 是纯文件校验，绝不因为缺少数据库地址而拒绝运行。
    """
    src = os.environ if source is None else source
    raw = src.get(PROMPTS_ROOT_ENV)
    if raw is not None and str(raw).strip() == "":
        raise ConfigError(f"{PROMPTS_ROOT_ENV} 不能是空白串；需要默认目录请直接 unset 该变量")
    if raw:
        base = Path(str(raw).strip()).expanduser()
    else:
        base = Path(__file__).resolve().parents[2] / "prompts" / "sai"
    if not base.is_dir():
        raise ConfigError(
            f"模板根目录不存在：{base}（可用 --root 或 {PROMPTS_ROOT_ENV} 指定）"
        )
    return base


@dataclass(frozen=True)
class Settings:
    database_url: str
    prompts_root: Path

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        source = os.environ if env is None else env
        url = _require_postgres(_read(source, REQUIRED_DB_ENV), REQUIRED_DB_ENV)
        root = Path(_read(source, REQUIRED_PROMPTS_ENV))
        return cls(database_url=url, prompts_root=root)


@dataclass(frozen=True)
class TestDbSettings:
    """测试库配置。库名必须以 _test 结尾，防止误连业务库跑破坏性用例。"""

    url: str

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "TestDbSettings":
        source = os.environ if env is None else env
        url = _require_postgres(_read(source, REQUIRED_TEST_DB_ENV), REQUIRED_TEST_DB_ENV)
        database = make_url(url).database or ""
        if not database.endswith("_test"):
            raise ConfigError(
                f"{REQUIRED_TEST_DB_ENV} 指向的库名必须以 _test 结尾，当前为 {database}"
            )
        return cls(url=url)
