"""meta.yaml 解析与校验。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from app.modules.sai.prompts.errors import PromptMetaError

REQUIRED_FIELDS: tuple[str, ...] = (
    "prompt_key",
    "version",
    "schema_ref",
    "variables",
    "models",
    "change_note",
    "active",
)

VARIABLE_FIELDS: tuple[str, ...] = ("name", "required", "redacted")


@dataclass(frozen=True)
class VariableSpec:
    name: str
    required: bool
    redacted: bool


@dataclass(frozen=True)
class PromptMeta:
    prompt_key: str
    version: int
    schema_ref: str
    variables: tuple[VariableSpec, ...]
    models: tuple[str, ...]
    change_note: str
    active: bool
    task_type: str
    meta_path: Path
    template_path: Path

    def variable_map(self) -> dict[str, VariableSpec]:
        return {spec.name: spec for spec in self.variables}


def _require_mapping(raw: Any, path: Path) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise PromptMetaError(f"{path} 顶层必须是映射（YAML mapping），实际为 {type(raw).__name__}")
    return raw


def _missing_fields(raw: dict[str, Any]) -> list[str]:
    return [field for field in REQUIRED_FIELDS if field not in raw]


def _parse_variables(raw: Any, path: Path) -> tuple[VariableSpec, ...]:
    if not isinstance(raw, list) or not raw:
        raise PromptMetaError(f"{path} 的 variables 必须是非空列表")
    specs: list[VariableSpec] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise PromptMetaError(f"{path} 的 variables[{index}] 必须是映射")
        absent = [field for field in VARIABLE_FIELDS if field not in item]
        if absent:
            joined = ", ".join(absent)
            raise PromptMetaError(
                f"{path} 的 variables[{index}] 缺少字段 {joined}"
            )
        name = str(item["name"]).strip()
        if not name:
            raise PromptMetaError(f"{path} 的 variables[{index}].name 不能为空")
        if name in seen:
            raise PromptMetaError(f"{path} 的 variables 中 {name} 重复声明")
        seen.add(name)
        specs.append(
            VariableSpec(
                name=name,
                required=bool(item["required"]),
                redacted=bool(item["redacted"]),
            )
        )
    return tuple(specs)


def parse_meta(path: Path, task_type: str, template_path: Path) -> PromptMeta:
    if not path.is_file():
        raise PromptMetaError(f"{path} 不存在")
    raw = _require_mapping(yaml.safe_load(path.read_text(encoding="utf-8")), path)
    missing = _missing_fields(raw)
    if missing:
        joined = ", ".join(missing)
        raise PromptMetaError(f"{path} 缺少必填字段 {joined}")
    models = raw["models"]
    if not isinstance(models, list) or not models:
        raise PromptMetaError(f"{path} 的 models 必须是非空列表")
    version = raw["version"]
    if not isinstance(version, int):
        raise PromptMetaError(f"{path} 的 version 必须是整数")
    return PromptMeta(
        prompt_key=str(raw["prompt_key"]).strip(),
        version=version,
        schema_ref=str(raw["schema_ref"]).strip(),
        variables=_parse_variables(raw["variables"], path),
        models=tuple(str(item) for item in models),
        change_note=str(raw["change_note"]).strip(),
        active=bool(raw["active"]),
        task_type=task_type,
        meta_path=path,
        template_path=template_path,
    )
