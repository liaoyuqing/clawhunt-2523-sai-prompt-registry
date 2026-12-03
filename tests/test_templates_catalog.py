"""模板目录：7 类任务齐全、约束段五条齐全、变量全部声明。"""

from __future__ import annotations

from pathlib import Path

from app.modules.sai.prompts.constraints import CONSTRAINT_MARKERS, has_heading, missing_constraints
from app.modules.sai.prompts.registry import PromptRegistry, variable_slots
from tests.conftest import PROJECT_ROOT, TASK_TYPES


def test_seven_directories(prom_root: Path) -> None:
    dirs = sorted(p.name for p in prom_root.iterdir() if p.is_dir())
    assert dirs == sorted(TASK_TYPES)


def test_every_template_has_five_markers(prom_root: Path) -> None:
    for meta in PromptRegistry(prom_root).scan():
        text = meta.template_path.read_text(encoding="utf-8")
        assert has_heading(text), meta.template_path
        assert missing_constraints(text) == [], meta.template_path
    assert len(CONSTRAINT_MARKERS) == 5


def test_every_slot_declared(prom_root: Path) -> None:
    for meta in PromptRegistry(prom_root).scan():
        text = meta.template_path.read_text(encoding="utf-8")
        declared = set(meta.variable_map())
        for name in variable_slots(text):
            assert name in declared, f"{meta.template_path} 的 {name} 未声明"


def test_every_meta_has_models(prom_root: Path) -> None:
    for meta in PromptRegistry(prom_root).scan():
        assert meta.models, meta.meta_path
        assert all(item for item in meta.models)

def test_schema_ref_resolves(prom_root: Path) -> None:
    """meta.yaml 的 schema_ref 必须指向仓库内真实存在的 JSON Schema。"""
    import json

    project_root = PROJECT_ROOT
    for meta in PromptRegistry(prom_root).scan():
        target = project_root / meta.schema_ref
        assert target.is_file(), f"{meta.meta_path} 的 schema_ref 指向缺失文件 {meta.schema_ref}"
        payload = json.loads(target.read_text(encoding="utf-8"))
        assert payload["type"] == "object"
        assert payload["required"]


def test_schema_forbids_extra_properties(prom_root: Path) -> None:
    import json

    for meta in PromptRegistry(prom_root).scan():
        payload = json.loads((PROJECT_ROOT / meta.schema_ref).read_text(encoding="utf-8"))
        assert payload["additionalProperties"] is False


def test_constraint_marker_count_is_five() -> None:
    assert [key for key, _ in CONSTRAINT_MARKERS] == [
        "json_only",
        "no_fabricated_source",
        "no_amount",
        "no_commitment",
        "null_when_unknown",
    ]

