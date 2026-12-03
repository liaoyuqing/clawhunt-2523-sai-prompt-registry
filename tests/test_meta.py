"""meta.yaml 解析：必填字段、变量三元组、版本与目录一致性。"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.modules.sai.prompts.errors import PromptMetaError
from app.modules.sai.prompts.meta import REQUIRED_FIELDS, parse_meta


def _meta_path(root: Path) -> Path:
    return root / "lead" / "v1" / "meta.yaml"


def test_required_fields_listed() -> None:
    assert REQUIRED_FIELDS == (
        "prompt_key",
        "version",
        "schema_ref",
        "variables",
        "models",
        "change_note",
        "active",
    )


def test_parse_ok(prom_root: Path) -> None:
    meta = parse_meta(_meta_path(prom_root), "lead", prom_root / "lead" / "v1" / "v1.md")
    assert meta.prompt_key == "sai.lead.extract"
    assert meta.version == 1
    assert meta.schema_ref == "schemas/sai/lead_extract.schema.json"
    assert meta.active is True
    assert meta.task_type == "lead"
    assert meta.variable_map()["raw_note"].required is True
    assert meta.variable_map()["raw_note"].redacted is True


def test_missing_change_note_raises(prom_root: Path) -> None:
    path = _meta_path(prom_root)
    text = path.read_text(encoding="utf-8").replace("change_note: 首次建立招商线索抽取模板\n", "")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(PromptMetaError) as excinfo:
        parse_meta(path, "lead", prom_root / "lead" / "v1" / "v1.md")
    assert "change_note" in str(excinfo.value)


def test_missing_models_raises(prom_root: Path) -> None:
    path = _meta_path(prom_root)
    text = path.read_text(encoding="utf-8")
    text = text.replace("models:\n  - qwen2.5-72b-instruct\n  - glm-4-plus\n", "")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(PromptMetaError) as excinfo:
        parse_meta(path, "lead", prom_root / "lead" / "v1" / "v1.md")
    assert "models" in str(excinfo.value)


def test_variable_missing_redacted_flag_raises(prom_root: Path) -> None:
    path = _meta_path(prom_root)
    text = path.read_text(encoding="utf-8").replace("    redacted: true\n", "", 1)
    path.write_text(text, encoding="utf-8")
    with pytest.raises(PromptMetaError) as excinfo:
        parse_meta(path, "lead", prom_root / "lead" / "v1" / "v1.md")
    assert "redacted" in str(excinfo.value)


def test_duplicate_variable_raises(prom_root: Path) -> None:
    path = _meta_path(prom_root)
    text = path.read_text(encoding="utf-8")
    anchor = "models:\n"
    assert anchor in text
    duplicate = "  - name: raw_note\n    required: false\n    redacted: true\n"
    text = text.replace(anchor, duplicate + anchor, 1)
    path.write_text(text, encoding="utf-8")
    with pytest.raises(PromptMetaError) as excinfo:
        parse_meta(path, "lead", prom_root / "lead" / "v1" / "v1.md")
    assert "重复" in str(excinfo.value)


def test_non_integer_version_raises(prom_root: Path) -> None:
    path = _meta_path(prom_root)
    path.write_text(
        path.read_text(encoding="utf-8").replace("version: 1", "version: one"),
        encoding="utf-8",
    )
    with pytest.raises(PromptMetaError) as excinfo:
        parse_meta(path, "lead", prom_root / "lead" / "v1" / "v1.md")
    assert "version" in str(excinfo.value)
