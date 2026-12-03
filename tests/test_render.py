"""render：白名单、必填、未声明变量槽、未脱敏标记、封闭世界、运行期敏感值六条拒绝路径。"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.modules.sai.prompts.errors import PromptVariableError
from app.modules.sai.prompts.registry import PromptRegistry, variable_slots


GOOD = {"raw_note": "会员企业 A 提到希望对接两家上游供应商", "source_channel": "线下活动"}


def test_render_replaces_slots(registry: PromptRegistry) -> None:
    rendered = registry.render("sai.lead.extract", GOOD)
    assert "会员企业 A 提到希望对接两家上游供应商" in rendered.text
    assert "{{raw_note}}" not in rendered.text
    assert "{{source_channel}}" not in rendered.text
    assert rendered.version == 1
    assert rendered.task_type == "lead"


def test_render_keeps_constraint_section(registry: PromptRegistry) -> None:
    rendered = registry.render("sai.lead.extract", GOOD)
    assert "只输出 JSON" in rendered.text
    assert "不得编造来源" in rendered.text
    assert "不得输出任何金额或价格" in rendered.text
    assert "无法判断时输出 null 并说明原因" in rendered.text


def test_missing_required_variable_raises(registry: PromptRegistry) -> None:
    with pytest.raises(PromptVariableError) as excinfo:
        registry.render("sai.lead.extract", {"source_channel": "线下活动"})
    assert "raw_note" in str(excinfo.value)
    assert excinfo.value.variables == ("raw_note",)


def test_extra_variable_raises(registry: PromptRegistry) -> None:
    payload = dict(GOOD)
    payload["unknown_var"] = "x"
    with pytest.raises(PromptVariableError) as excinfo:
        registry.render("sai.lead.extract", payload)
    assert "unknown_var" in str(excinfo.value)
    assert excinfo.value.variables == ("unknown_var",)


def test_undeclared_slot_in_template_raises(prom_root: Path) -> None:
    template = prom_root / "lead" / "v1" / "v1.md"
    template.write_text(
        template.read_text(encoding="utf-8") + "\n补充：{{unknown_var}}\n",
        encoding="utf-8",
    )
    registry = PromptRegistry(prom_root)
    with pytest.raises(PromptVariableError) as excinfo:
        registry.render("sai.lead.extract", GOOD)
    assert "unknown_var" in str(excinfo.value)
    assert "未声明变量" in str(excinfo.value)


def test_unredacted_variable_refuses_render(prom_root: Path) -> None:
    meta = prom_root / "lead" / "v1" / "meta.yaml"
    text = meta.read_text(encoding="utf-8").replace("    redacted: true", "    redacted: false", 1)
    meta.write_text(text, encoding="utf-8")
    registry = PromptRegistry(prom_root)
    with pytest.raises(PromptVariableError) as excinfo:
        registry.render("sai.lead.extract", GOOD)
    assert "raw_note" in str(excinfo.value)
    assert "redacted" in str(excinfo.value)


def test_optional_unredacted_variable_blocks_when_passed(prom_root: Path) -> None:
    """可选变量标成 redacted: false 后，只要调用方传了它就必须拒绝。"""
    meta = prom_root / "lead" / "v1" / "meta.yaml"
    text = meta.read_text(encoding="utf-8")
    head, sep, tail = text.rpartition("    redacted: true")
    assert sep
    meta.write_text(head + "    redacted: false" + tail, encoding="utf-8")
    registry = PromptRegistry(prom_root)
    with pytest.raises(PromptVariableError) as excinfo:
        registry.render("sai.lead.extract", GOOD)
    assert "source_channel" in str(excinfo.value)


def test_render_rejects_residual_optional_slot(registry: PromptRegistry) -> None:
    """封闭世界：可选变量不传时不能把 {{source_channel}} 槽位丢给模型，必须拒绝且不返回产物。"""
    with pytest.raises(PromptVariableError) as excinfo:
        registry.render("sai.lead.extract", {"raw_note": "会员企业 B 询问政策"})
    assert excinfo.value.variables == ("source_channel",)
    assert "source_channel" in str(excinfo.value)
    assert "残留" in str(excinfo.value)


def test_render_optional_slot_passed_leaves_no_slot(registry: PromptRegistry) -> None:
    """正向对照：可选变量传了值，渲染成功且产物里一个槽都不剩。"""
    rendered = registry.render(
        "sai.lead.extract", {"raw_note": "会员企业 B 询问政策", "source_channel": "线下活动"}
    )
    assert variable_slots(rendered.text) == tuple()


def test_render_returns_template_sha256(registry: PromptRegistry, prom_root: Path) -> None:
    import hashlib

    rendered = registry.render("sai.lead.extract", GOOD)
    expected = hashlib.sha256((prom_root / "lead" / "v1" / "v1.md").read_bytes()).hexdigest()
    assert rendered.template_sha256 == expected


def test_render_rejects_phone_number_value(registry: PromptRegistry) -> None:
    """运行期兜底：meta.yaml 标了 redacted: true，实际值仍是手机号 → 拒绝，且消息不回显号码。"""
    phone = "13800138000"
    payload = {"raw_note": f"会员企业联系人 {phone}", "source_channel": "线下活动"}
    with pytest.raises(PromptVariableError) as excinfo:
        registry.render("sai.lead.extract", payload)
    assert excinfo.value.variables == ("raw_note",)
    assert "手机号" in str(excinfo.value)
    assert phone not in str(excinfo.value)


def test_render_rejects_email_value(registry: PromptRegistry) -> None:
    payload = {"raw_note": "联系邮箱 buyer.team@example.com", "source_channel": "线下活动"}
    with pytest.raises(PromptVariableError) as excinfo:
        registry.render("sai.lead.extract", payload)
    assert excinfo.value.variables == ("raw_note",)
    assert "邮箱" in str(excinfo.value)
    assert "buyer.team@example.com" not in str(excinfo.value)


def test_render_accepts_plain_text_value(registry: PromptRegistry) -> None:
    """正向对照：普通文本不含敏感形态时照常渲染。"""
    rendered = registry.render(
        "sai.lead.extract",
        {"raw_note": "会员企业 A 洽谈仓储与干线运输合作", "source_channel": "线下活动"},
    )
    assert "仓储与干线运输合作" in rendered.text
