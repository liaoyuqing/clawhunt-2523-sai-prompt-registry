"""测试夹具：模板目录副本、注册表、真库引擎。"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CATALOG_ROOT = PROJECT_ROOT / "prompts" / "sai"
TASK_TYPES = (
    "lead",
    "company",
    "intent",
    "outreach",
    "followup",
    "risk",
    "summary",
)


@pytest.fixture()
def prom_root(tmp_path: Path) -> Path:
    """把仓库内的模板目录整体复制到临时目录，供每个用例独立改写。"""
    target = tmp_path / "prompts" / "sai"
    shutil.copytree(CATALOG_ROOT, target)
    return target


@pytest.fixture()
def registry(prom_root: Path):
    from app.modules.sai.prompts.registry import PromptRegistry

    return PromptRegistry(prom_root)


@pytest.fixture()
def run_lint(prom_root: Path):
    """以子进程跑真实 CLI，返回 CompletedProcess。"""

    def _run(extra_args: list[str] | None = None) -> subprocess.CompletedProcess[str]:
        args = [sys.executable, "-m", "app.modules.sai.prompts", "lint"]
        if extra_args:
            args.extend(extra_args)
        else:
            args.extend(["--root", str(prom_root)])
        env = dict(os.environ)
        env["PYTHONPATH"] = str(PROJECT_ROOT)
        env["PYTHONIOENCODING"] = "utf-8"
        return subprocess.run(
            args,
            cwd=str(PROJECT_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )

    return _run


@pytest.fixture(scope="session")
def db_url() -> str:
    from app.core.config import TestDbSettings

    return TestDbSettings.from_env().url


@pytest.fixture(scope="session")
def migrated_engine(db_url: str) -> Engine:
    """对测试库跑一次 alembic upgrade head，确保表由迁移建立而非 create_all。"""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(PROJECT_ROOT)
    env["SAI_DATABASE_URL"] = db_url
    env["SAI_PROMPTS_ROOT"] = str(CATALOG_ROOT)
    # 每次会话都从空 schema 由迁移重建，确保库里一定是 0001 的最新 DDL（含 CHECK 约束）。
    reset = create_engine(db_url, future=True)
    with reset.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    reset.dispose()
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(PROJECT_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=180,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    engine = create_engine(db_url, future=True)
    yield engine
    engine.dispose()


@pytest.fixture()
def clean_db(migrated_engine: Engine) -> Engine:
    with migrated_engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE sai_task"))
    return migrated_engine
