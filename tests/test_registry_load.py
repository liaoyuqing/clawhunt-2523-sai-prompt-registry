"""PromptRegistry.load：active 解析、版本切换、未知版本与多 active 拒绝。"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from app.modules.sai.prompts.errors import PromptMetaError, PromptNotFoundError
from app.modules.sai.prompts.registry import PromptRegistry


def _clone_version(prom_root: Path, task: str, src: str, dst: str, active: bool) -> None:
    source = prom_root / task / src
    target = prom_root / task / dst
    shutil.copytree(source, target)
    meta = target / "meta.yaml"
    text = meta.read_text(encoding="utf-8")
    number = dst.lstrip("v")
    text = text.replace("version: " + src.lstrip("v"), "version: " + number)
    text = text.replace("active: true", f"active: {str(active).lower()}")
    text = text.replace("change_note: ", "change_note: 追加版本 " + dst + "；")
    meta.write_text(text, encoding="utf-8")
    (target / f"{src}.md").rename(target / f"{dst}.md")


def test_scan_finds_seven_task_types(prom_root: Path) -> None:
    metas = PromptRegistry(prom_root).scan()
    assert len(metas) == 7
    assert len({meta.task_type for meta in metas}) == 7


def test_load_default_returns_active(registry: PromptRegistry) -> None:
    meta = registry.load("sai.lead.extract")
    assert meta.version == 1
    assert meta.active is True


def test_load_explicit_version(registry: PromptRegistry) -> None:
    assert registry.load("sai.lead.extract", version=1).version == 1


def test_load_unknown_key_raises(registry: PromptRegistry) -> None:
    with pytest.raises(PromptNotFoundError) as excinfo:
        registry.load("sai.lead.missing")
    assert "sai.lead.missing" in str(excinfo.value)


def test_load_unknown_version_lists_available(registry: PromptRegistry) -> None:
    with pytest.raises(PromptNotFoundError) as excinfo:
        registry.load("sai.lead.extract", version=9)
    assert "已有版本" in str(excinfo.value)


def test_two_active_versions_rejected(prom_root: Path) -> None:
    _clone_version(prom_root, "lead", "v1", "v2", active=True)
    registry = PromptRegistry(prom_root)
    with pytest.raises(PromptMetaError) as excinfo:
        registry.load("sai.lead.extract")
    assert "多个 active" in str(excinfo.value)


def test_active_switch_moves_default(prom_root: Path) -> None:
    _clone_version(prom_root, "lead", "v1", "v2", active=True)
    old_meta = prom_root / "lead" / "v1" / "meta.yaml"
    old_meta.write_text(
        old_meta.read_text(encoding="utf-8").replace("active: true", "active: false"),
        encoding="utf-8",
    )
    registry = PromptRegistry(prom_root)
    assert registry.load("sai.lead.extract").version == 2
    assert registry.load("sai.lead.extract", version=1).active is False


def test_version_directory_mismatch_rejected(prom_root: Path) -> None:
    meta = prom_root / "lead" / "v1" / "meta.yaml"
    meta.write_text(
        meta.read_text(encoding="utf-8").replace("version: 1", "version: 3"),
        encoding="utf-8",
    )
    with pytest.raises(PromptMetaError) as excinfo:
        PromptRegistry(prom_root).scan()
    assert "不一致" in str(excinfo.value)


def test_missing_root_raises(tmp_path: Path) -> None:
    with pytest.raises(PromptNotFoundError):
        PromptRegistry(tmp_path / "absent").scan()
