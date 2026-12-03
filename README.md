# 招商 AI 提示词模板目录、渲染与版本留存

会员空间平台 Stage v「招商 AI」模块的提示词基础设施：7 类招商任务的模板目录、
带白名单与脱敏门禁的渲染器、版本解析（active 唯一）与每次调用的哈希留痕。
全部数据为虚构样例，不含任何真实企业或个人数据。

## 目录结构

```
app/
  core/            config（DB 项必填缺失即 ConfigError；模板目录可回落）与 db
  modules/sai/
    models.py      SaiTask 映射（sai_task 表）
    recorder.py    渲染结果落库
    prompts/
      registry.py  PromptRegistry：scan / load / render / collect_problems
      meta.py      meta.yaml 解析与校验
      constraints.py 五条系统约束的可检文本
      errors.py    PromptVariableError 等异常
      __main__.py  python -m app.modules.sai.prompts lint（纯文件校验，不读 DB 配置）
prompts/sai/<task_type>/v<n>/{v<n>.md, meta.yaml}   7 类任务 × 1 个版本
schemas/sai/<语义>.schema.json                     meta.yaml 的 schema_ref 指向
alembic/                                           迁移 0001_create_sai_task
tests/                                             59 条用例（其中 11 条标 db）
tools/                                             collect_evidence / negative_control / check_ac
docs/checks/                                       真实运行日志
```

7 类任务：`lead`（招商线索抽取）、`company`（企业画像摘要）、`intent`（意向分级）、
`outreach`（触达话术草稿）、`followup`（跟进计划）、`risk`（风险提示）、
`summary`（会面纪要摘要）。

## 环境要求

- Python 3.11+
- PostgreSQL 16（`gen_random_uuid()` 由 16 的内核提供，不依赖 pgcrypto 扩展）
- 依赖见 `requirements.txt`

## 配置（DB 项必填，模板目录可回落）

| 环境变量 | 必填 | 说明 |
| --- | --- | --- |
| `SAI_DATABASE_URL` | 是 | 业务库连接串，必须是 `postgresql+` 方言 |
| `SAI_TEST_DATABASE_URL` | 是（仅测试） | 测试库，库名必须以 `_test` 结尾 |
| `SAI_PROMPTS_ROOT` | 否 | 模板根目录；不设时由 `prompts_root_from_env()` 回落到仓库内 `prompts/sai` |

需求未给数据库连接串任何默认值，故两项 DB 配置一律必填：缺失、空白串或非 `postgresql+`
方言都会抛 `ConfigError` 并拒绝启动（`app/core/config.py`）。模板目录不是数据库配置，
`lint` 只走 `prompts_root_from_env()`，因此干净 clone 后零环境变量即可执行模板体检。
仓库只有 `.env.example`，`.env` 已进 `.gitignore`。

## 安装

```bash
python -m venv .venv
.venv/Scripts/activate      # Windows；POSIX 用 source .venv/bin/activate
pip install -r requirements.txt
```

## 建表

```bash
export SAI_DATABASE_URL=...        # PowerShell 用 $env:SAI_DATABASE_URL=...
python -m alembic upgrade head
```

预期输出末行：`INFO  [alembic.runtime.migration] Running upgrade  -> 0001_create_sai_task, 建立 sai_task 表（招商 AI 提示词调用留痕）。`，
随后 `python -m alembic current` 打印 `0001_create_sai_task (head)`。
`python tools/capture_migration.py` 会在一个临时空库上重跑同一条命令，把真实输出写进
`docs/checks/alembic-upgrade.log`（已迁移的库上不会打印 Running upgrade，故需要空库取证）。

## 模板体检（AC1 的入口）

```bash
python -m app.modules.sai.prompts lint
```

干净目录输出 `LINT OK root=...` 并退出码 0；任一模板缺 `meta.yaml` 必填字段、缺系统约束段
任一约束条目、或模板里出现未声明的变量槽时，逐条打印 `CONSTRAINT ...` / `META ...` /
`VARIABLE ...` 到 stderr，末行 `LINT FAILED problems=<n> root=...`，退出码 1。

## 渲染与留痕

```python
from pathlib import Path
from sqlalchemy.orm import Session
from app.core.config import Settings
from app.core.db import build_engine, build_session_factory
from app.modules.sai.prompts.registry import PromptRegistry
from app.modules.sai.recorder import record_call

settings = Settings.from_env()
registry = PromptRegistry(settings.prompts_root)
rendered = registry.render(
    "sai.lead.extract",
    {"raw_note": "会员企业询问仓储资源", "source_channel": "转介绍"},
)
engine = build_engine(settings)
with build_session_factory(engine)() as session:
    record_call(session, rendered, org_id=org_id, site_id=site_id, created_by="agent-001")
    session.commit()
```

`rendered.template_sha256` 即 `sha256(模板文件字节)`，与落库的 `sai_task.template_sha256`
完全一致。

## 渲染门禁（五条拒绝路径，全部 `PromptVariableError`）

1. 模板里出现 `meta.yaml` 未声明的变量槽；
2. 调用方传入 `meta.yaml` 未声明的变量；
3. 缺少 `required: true` 的变量；
4. 参与渲染的变量在 `meta.yaml` 里没有 `redacted: true`。
5. 渲染后仍残留 `{{...}}` 槽位（封闭世界：可选变量不传即视为调用方遗漏，直接拒绝，
   而不是把槽位留给模型——模型可能把它当待填字段或字面数据写进 JSON）。

第 4 条是需求原文的硬要求：调用方必须先声明该变量承载的是脱敏值，否则拒绝渲染。
第 5 条保证渲染产物是封闭世界；因此可选变量要么传值，要么在 `meta.yaml` 标 `required: true`。

## 变量快照尺寸上限

`recorder.serialize_variables()` 把变量快照 `json.dumps(ensure_ascii=False)` 后按 UTF-8 字节计数，
超过 `MAX_VARIABLES_JSON_BYTES = 8192` 直接抛 `PromptVariableError` 且不写库；
`sai_task` 表另有 `CHECK octet_length(variables_json::text) <= 8192`
（`ck_sai_task_variables_json_size`）作为库层第二道闸。

## 测试

```bash
# 不连库子集（48 条）
python -m pytest -m "not db" -q

# 全量（需真 PostgreSQL 16，59 条）
python -m pytest -q
```

本次实测末行分别见 `docs/checks/pytest-nodb.log` 与 `docs/checks/pytest-full.log`。

## 证据与自检脚本

- `python tools/collect_evidence.py --suite all`：跑固定命令序列，把真实输出写进 `docs/checks/`。
- `python tools/negative_control.py`：把五处守卫（约束段、白名单、redacted、封闭性、8KB 上限）
  各改坏一次，确认对应用例变红，再还原确认全绿。
- `python tools/check_ac.py`：把 4 条 AC 跑成 PASS/FAIL 表，落 `docs/checks/ac-states.log`。
- `python tools/demo_lint_failure.py`：在临时副本上做两处破坏（缺 `change_note`、缺约束第 3 条），
  记录两次真实非零退出与点名输出，落 `docs/checks/lint-failure.log`。

## 对接点（本单无外部依赖）

- `sai_task` 只做留痕，不承载业务状态；后续调度工单按 `prompt_key` + `version` 反查模板快照即可复现。
- 模型调用方不在本单范围：`meta.yaml` 的 `models` 只声明适用模型清单，不含任何推理 SDK，
  也不含向境外发送数据的第三方库。
- 与 CRM / 知识库的对接留待其他工单，本仓库不 import 任何 CRM 模块。
