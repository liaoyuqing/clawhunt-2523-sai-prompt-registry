"""把一次渲染调用写进 sai_task。"""

from __future__ import annotations

import json
import uuid
from typing import Mapping

from sqlalchemy.orm import Session

from app.modules.sai.models import SaiTask
from app.modules.sai.prompts.registry import RenderedPrompt


def record_call(
    session: Session,
    rendered: RenderedPrompt,
    *,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    created_by: str,
) -> SaiTask:
    """写入 prompt_key / version / template_sha256 三项，并落变量快照。"""
    row = SaiTask(
        org_id=org_id,
        site_id=site_id,
        created_by=created_by,
        prompt_key=rendered.prompt_key,
        version=rendered.version,
        template_sha256=rendered.template_sha256,
        task_type=rendered.task_type,
        variables_json=json.loads(json.dumps(dict(rendered.variables))),
    )
    session.add(row)
    session.flush()
    return row


def record_variables(variables: Mapping[str, str]) -> dict:
    """变量快照只保留字符串值，供 JSONB 落库。"""
    return {str(key): str(value) for key, value in variables.items()}
