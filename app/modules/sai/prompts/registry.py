"""PromptRegistry：目录扫描、版本解析、白名单渲染与哈希留痕。"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from app.modules.sai.prompts.constraints import missing_constraints
from app.modules.sai.prompts.errors import (
    PromptMetaError,
    PromptNotFoundError,
    PromptVariableError,
)
from app.modules.sai.prompts.meta import PromptMeta, VariableSpec, parse_meta
from app.modules.sai.prompts.safety import scan_sensitive

VAR_SLOT = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
VERSION_DIR = re.compile(r"^v(\d+)$")


def _join(names: tuple[str, ...] | list[str]) -> str:
    return ", ".join(names)


@dataclass(frozen=True)
class RenderedPrompt:
    prompt_key: str
    version: int
    task_type: str
    template_sha256: str
    text: str
    variables: Mapping[str, str]


def sha256_of(path: Path) -> str:
    """对模板文件原始字节做 SHA-256，不对换行符做任何归一化。"""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def variable_slots(text: str) -> tuple[str, ...]:
    return tuple(VAR_SLOT.findall(text))


class PromptRegistry:
    def __init__(self, root: Path) -> None:
        self._root = Path(root)
        self._by_key: dict[str, dict[int, PromptMeta]] = {}
        self._loaded = False

    @property
    def root(self) -> Path:
        return self._root

    def reload(self) -> "PromptRegistry":
        self._by_key = {}
        self._loaded = False
        self.scan()
        return self

    def scan(self) -> tuple[PromptMeta, ...]:
        """遍历 <root>/<task_type>/v<n>.md，并加载同目录 meta.yaml。"""
        if not self._root.is_dir():
            raise PromptNotFoundError(f"模板根目录不存在：{self._root}")
        found: list[PromptMeta] = []
        for task_dir in sorted(p for p in self._root.iterdir() if p.is_dir()):
            for version_dir in sorted(task_dir.iterdir()):
                if not version_dir.is_dir():
                    continue
                matched = VERSION_DIR.match(version_dir.name)
                if matched is None:
                    continue
                template = version_dir / f"{version_dir.name}.md"
                if not template.is_file():
                    raise PromptMetaError(f"{template} 不存在")
                meta = parse_meta(version_dir / "meta.yaml", task_dir.name, template)
                if meta.version != int(matched.group(1)):
                    raise PromptMetaError(
                        f"{meta.meta_path} 的 version={meta.version} 与目录名 {version_dir.name} 不一致"
                    )
                found.append(meta)
        for meta in found:
            self._by_key.setdefault(meta.prompt_key, {})[meta.version] = meta
        self._loaded = True
        return tuple(found)

    def _ensure(self) -> None:
        if not self._loaded:
            self.scan()

    def all_metas(self) -> tuple[PromptMeta, ...]:
        self._ensure()
        return tuple(
            meta for versions in self._by_key.values() for meta in versions.values()
        )

    def load(self, prompt_key: str, version: int | None = None) -> PromptMeta:
        """version 为 None 时取 active 版本；同一 key 多个 active 视为元数据错误。"""
        self._ensure()
        versions = self._by_key.get(prompt_key)
        if not versions:
            raise PromptNotFoundError(f"未知 prompt_key：{prompt_key}")
        if version is not None:
            if version in versions:
                return versions[version]
            available = _join([str(v) for v in sorted(versions)])
            raise PromptNotFoundError(
                f"{prompt_key} 没有 version={version}；已有版本：{available}"
            )
        actives = [meta for meta in versions.values() if meta.active]
        if not actives:
            raise PromptNotFoundError(f"{prompt_key} 没有 active: true 的版本")
        if len(actives) > 1:
            listed = _join([f"v{meta.version}" for meta in sorted(actives, key=lambda m: m.version)])
            raise PromptMetaError(
                f"{prompt_key} 存在多个 active 版本（{listed}），拒绝静默择一"
            )
        return actives[0]

    def render(
        self,
        prompt_key: str,
        variables: Mapping[str, Any],
        version: int | None = None,
    ) -> RenderedPrompt:
        """按白名单渲染；六条拒绝路径全部抛 PromptVariableError。"""
        meta = self.load(prompt_key, version)
        raw = meta.template_path.read_text(encoding="utf-8")
        declared = meta.variable_map()

        # 路径一：模板里出现未声明的变量槽
        used = variable_slots(raw)
        undeclared_in_template = tuple(
            dict.fromkeys(name for name in used if name not in declared)
        )
        if undeclared_in_template:
            raise PromptVariableError(
                f"{meta.template_path} 使用了未声明变量：{_join(list(undeclared_in_template))}",
                variables=undeclared_in_template,
            )

        # 路径二：调用方多传了白名单外变量
        extra = tuple(sorted(set(variables) - set(declared)))
        if extra:
            raise PromptVariableError(
                f"{prompt_key} v{meta.version} 收到白名单外变量：{_join(list(extra))}",
                variables=extra,
            )

        # 路径三：缺少必填变量
        missing = tuple(
            sorted(
                spec.name
                for spec in meta.variables
                if spec.required and spec.name not in variables
            )
        )
        if missing:
            raise PromptVariableError(
                f"{prompt_key} v{meta.version} 缺少必填变量：{_join(list(missing))}",
                variables=missing,
            )

        # 路径四：进入渲染的变量必须已在 meta.yaml 声明为脱敏值
        pending = set(variables) | {spec.name for spec in meta.variables if spec.required}
        unredacted = tuple(
            sorted(name for name in pending if not _is_redacted(declared[name]))
        )
        if unredacted:
            raise PromptVariableError(
                f"{prompt_key} v{meta.version} 变量未标记 redacted: true，拒绝渲染：{_join(list(unredacted))}",
                variables=unredacted,
            )

        # 封闭世界：渲染产物不允许残留任何 {{...}} 槽位；可选变量不传即视为调用方遗漏，
        # 直接拒绝，而不是把槽位丢给模型（模型可能把 {{x}} 当待填字段或当字面数据写进 JSON）。
        rendered = VAR_SLOT.sub(
            lambda match: (
                _as_text(variables[match.group(1)])
                if match.group(1) in variables
                else match.group(0)
            ),
            raw,
        )

        # 路径五：封闭性断言——渲染完必须一个槽都不剩
        residual = variable_slots(rendered)
        if residual:
            raise PromptVariableError(
                f"{prompt_key} v{meta.version} 渲染后仍残留未替换变量槽："
                f"{_join(list(residual))}（可选变量也要么传值、要么在 meta.yaml 标 required: true）",
                variables=residual,
            )

        # 路径六：运行期敏感值兜底——redacted 只是声明，配置写错时静态标记兜不住
        for name, value in variables.items():
            labels = scan_sensitive(_as_text(value))
            if labels:
                raise PromptVariableError(
                    f"{prompt_key} v{meta.version} 变量 {name} 疑似含{_join(list(labels))}，"
                    "拒绝渲染（脱敏标记只是声明，运行期必须再拦一次）",
                    variables=(name,),
                )
        return RenderedPrompt(
            prompt_key=meta.prompt_key,
            version=meta.version,
            task_type=meta.task_type,
            template_sha256=sha256_of(meta.template_path),
            text=rendered,
            variables={name: _as_text(value) for name, value in variables.items()},
        )


def _is_redacted(spec: VariableSpec) -> bool:
    return spec.redacted is True


def _as_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    return str(value)


def collect_problems(registry: PromptRegistry) -> list[str]:
    """lint 的问题清单：meta 完整性、约束段、变量槽与声明的一致性。"""
    problems: list[str] = []
    try:
        metas = registry.scan()
    except Exception as exc:  # noqa: BLE001 - lint 需把任意元数据错误转成问题项
        return [f"META {exc}"]
    for meta in metas:
        text = meta.template_path.read_text(encoding="utf-8")
        for key in missing_constraints(text):
            problems.append(f"CONSTRAINT {meta.template_path} 缺少约束条目 {key}")
        declared = set(meta.variable_map())
        for name in variable_slots(text):
            if name not in declared:
                problems.append(
                    f"VARIABLE {meta.template_path} 变量槽 {name} 未在 meta.yaml 声明"
                )
    return problems
