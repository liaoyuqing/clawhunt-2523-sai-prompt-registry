# 测试库准备（PostgreSQL 16）

本单的 AC4 需要在真实 PostgreSQL 16 上落库验证，不接受 SQLite。

## 本次实测所用实例

- 版本：`PostgreSQL 16.16 on x86_64-pc-linux-gnu`（`select version()` 原样输出见下）
- 访问方式：本机端口转发到该实例，连接串由环境变量 `SAI_TEST_DATABASE_URL` 注入，库名 `clawhunt2523_test`
- 建库语句：`CREATE DATABASE clawhunt2523_test;`（库名以 `_test` 结尾，`TestDbSettings` 会强制校验此前缀）
- 测试前不预建任何表：`tests/conftest.py` 的 `migrated_engine` 夹具用 `python -m alembic upgrade head` 建表，
  因此 `sai_task` 一定来自迁移脚本而不是 `create_all`。

## 复现步骤

```bash
psql -h <host> -p <port> -U <user> -d postgres -c "CREATE DATABASE clawhunt2523_test;"
export SAI_DATABASE_URL=<url>/clawhunt2523_test
export SAI_TEST_DATABASE_URL=<url>/clawhunt2523_test
export SAI_PROMPTS_ROOT=prompts/sai
python -m alembic upgrade head
python -m pytest -q
```

## 版本自证

`select version()` 本次实测输出：

```text
PostgreSQL 16.16 on x86_64-pc-linux-gnu, compiled by gcc (GCC) 12.3.0 20230508 (Anolis OS 12.3.0-15), 64-bit
```

## 说明

- 迁移里不使用 `pgcrypto`：`gen_random_uuid()` 自 PostgreSQL 13 起属于内核，目标实例未安装 pgcrypto
  扩展时迁移仍能成功（首次尝试 `CREATE EXTENSION pgcrypto` 报 `extension "pgcrypto" is not available`，
  故从迁移中去掉该语句）。
- 账号口令不进仓库、不进正文，只由运行环境注入。
