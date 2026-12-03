"""配置：缺环境变量即 ConfigError（fail-closed），测试库名必须 _test 结尾。"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import (
    REQUIRED_DB_ENV,
    REQUIRED_PROMPTS_ENV,
    Settings,
    TestDbSettings as DbTestSettings,
)
from app.core.errors import ConfigError

GOOD_URL = "postgresql+psycopg://user:secret@db.example.internal:5432/sai"


def test_settings_ok() -> None:
    settings = Settings.from_env(
        {REQUIRED_DB_ENV: GOOD_URL, REQUIRED_PROMPTS_ENV: "prompts/sai"}
    )
    assert settings.database_url == GOOD_URL
    assert settings.prompts_root == Path("prompts/sai")


def test_missing_database_url_raises_config_error() -> None:
    with pytest.raises(ConfigError) as excinfo:
        Settings.from_env({REQUIRED_PROMPTS_ENV: "prompts/sai"})
    assert REQUIRED_DB_ENV in str(excinfo.value)


def test_missing_prompts_root_falls_back_to_repo_default() -> None:
    """模板目录不是数据库配置：未设时回落到仓库内 prompts/sai，而不是拒绝启动。"""
    settings = Settings.from_env({REQUIRED_DB_ENV: GOOD_URL})
    assert settings.prompts_root.name == "sai"
    assert settings.prompts_root.parent.name == "prompts"


def test_blank_prompts_root_still_raises() -> None:
    with pytest.raises(ConfigError) as excinfo:
        Settings.from_env({REQUIRED_DB_ENV: GOOD_URL, REQUIRED_PROMPTS_ENV: "   "})
    assert REQUIRED_PROMPTS_ENV in str(excinfo.value)


def test_blank_value_is_missing() -> None:
    with pytest.raises(ConfigError):
        Settings.from_env({REQUIRED_DB_ENV: "   ", REQUIRED_PROMPTS_ENV: "prompts/sai"})


def test_non_postgres_dialect_rejected() -> None:
    with pytest.raises(ConfigError):
        Settings.from_env(
            {REQUIRED_DB_ENV: "sqlite:///local.db", REQUIRED_PROMPTS_ENV: "prompts/sai"}
        )


def test_test_settings_require_suffix() -> None:
    with pytest.raises(ConfigError) as excinfo:
        DbTestSettings.from_env(
            {"SAI_TEST_DATABASE_URL": "postgresql+psycopg://user:secret@db.example.internal:5432/sai"}
        )
    assert "_test" in str(excinfo.value)


def test_test_settings_accept_suffix() -> None:
    settings = DbTestSettings.from_env(
        {
            "SAI_TEST_DATABASE_URL": (
                "postgresql+psycopg://user:secret@db.example.internal:5432/sai_test"
            )
        }
    )
    assert settings.url.endswith("sai_test")
