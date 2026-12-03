"""把一次渲染调用写进 sai_task。"""

from __future__ import annotations

import json
import uuid
from typing import Mapping

from sqlalchemy.orm import Session

from app.modules.sai.models import SaiTask
from app.modules.sai.prompts.errors import PromptVariableError
from app.modules.sai.prompts.registry import RenderedPrompt

# 变量快照落库上限：防止恶意或失误的长文本把业务表撑大（库层另有 CHECK 兜底）
MAX_VARIABLES_JSON_BYTES = 8192


def serialize_variables(variables: Mapping[str, object]) -> str:
    """把变量快照序列化成 JSON，并强制 8KB 上限；超限抛错，调用方不得写库。"""
    payload = json.dumps({str(k): v for k, v in variables.items()}, ensure_ascii=False)
    size = len(payload.encode("utf-8"))
    if size > MAX_VARIABLES_JSON_BYTES:
        raise PromptVariableError(
            f"变量快照序列化后 {size} 字节，超过上限 {MAX_VARIABLES_JSON_BYTES}"
            "；请拆分任务或只在模板里引用必要变量"
        )
    return payload


def record_call(
    session: Session,
    rendered: RenderedPrompt,
    *,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    created_by: str,
) -> SaiTask:
    """写入 prompt_key / version / template_sha256 三项，并落变量快照。"""
    payload = serialize_variables(rendered.variables)
    row = SaiTask(
        org_id=org_id,
        site_id=site_id,
        created_by=created_by,
        prompt_key=rendered.prompt_key,
        version=rendered.version,
        template_sha256=rendered.template_sha256,
        task_type=rendered.task_type,
        variables_json=json.loads(payload),
    )
    session.add(row)
    session.flush()
    return row


def record_variables(variables: Mapping[str, str]) -> dict:
    """变量快照只保留字符串值，供 JSONB 落库。"""
    return {str(key): str(value) for key, value in variables.items()}
