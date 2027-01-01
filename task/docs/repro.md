# repro.md — 复现说明（原生 PostgreSQL 16.10 + Python 3.12）

> 造题机没有 Docker / make：`Dockerfile`、`docker-compose.yml`、`Makefile`、`solution/solve.sh`、`tests/test.sh`
> **未在本机容器里执行**，只做了静态检查（`bash -n`）；以下全部命令均在**原生 PostgreSQL 16.10 + venv Python 3.12**
> 上真实执行并通过（原始输出见 `logs/`）。

## 1. 准备

- Python 3.12 虚拟环境：Django 5.2.20、djangorestframework 3.18.3、psycopg 3.3.11、pytest 9.2.0（`requirements-dev.txt`）。
- PostgreSQL 16.10，`trust` 认证，用户 `postgres`，默认地址 `127.0.0.1:54329`（可用 `NEST_PG_HOST/NEST_PG_PORT/NEST_PG_USER` 覆盖）。
- 通用环境变量：`NEST_DEBUG=0`、`NEST_SECRET_KEY`（≥50 字符）、`NEST_DB_NAME=<一次性库名>`、
  `NEST_DB_HOST=127.0.0.1`、`NEST_DB_PORT=54329`、`NEST_DB_USER=postgres`、
  `NEST_LOG_FILE=<临时日志>`、`NEST_MEDIA_ROOT=<临时目录>`。

## 2. 运行初始工程（task/initial）

```bash
# 建库
psql -h 127.0.0.1 -p 54329 -U postgres -d postgres -c "CREATE DATABASE nest_repro_init"
cd task/initial
python -X utf8 manage.py migrate --noinput
python -X utf8 scripts/seed.py                 # 20000 会员 / 24000 帖 / 48000 评论 / 40000 关注 / 6000 举报 / 1000 附件 / 30000 私信
python -X utf8 manage.py test tests.legacy -v 1   # Ran 22 tests ... OK
```

## 3. 运行参考解（solution/reference）

```bash
psql -h 127.0.0.1 -p 54329 -U postgres -d postgres -c "CREATE DATABASE nest_repro_ref"
cd solution/reference
python -X utf8 manage.py migrate --noinput     # 含 5 个 0002 迁移（PII 加密、审计链+触发器、索引）
python -X utf8 scripts/seed.py
python -X utf8 manage.py test tests.legacy -v 1   # Ran 22 tests ... OK
```

## 4. 独立判分器（一次性副本 + 一次性数据库 + 真实 runserver HTTP）

```bash
cd <pkg 根目录>
python -X utf8 verifier/run_verifier.py --target solution/reference --out verifier/report.json
# -> TOTAL 71/71 passed, 0 failed ... -> PASS
python -X utf8 verifier/run_verifier.py --target task/initial --out verifier/initial-report.json
# -> TOTAL 18/71 passed, 53 failed ... -> FAIL
python -X utf8 verifier/check_discrimination.py      # 9 个偷懒变体 FAIL + ALT 71/71 PASS
python -X utf8 tools/mutate_tests.py                 # 14 个单缺陷变异全部被杀
```

判分器的 SQL 预算（F02）通过内嵌的 PG 线协议计数代理（把目标的 `NEST_DB_HOST/PORT` 指到代理）按连接统计
`Query/Execute` 帧，不依赖共享日志文件；F03/F04 用 `EXPLAIN` 检查索引。

## 5. 题包自检与固定点

```bash
python -X utf8 tools/check_package.py              # 写 package-report.json（5/5 parts）
python -X utf8 tools/make_manifest.py              # 生成 MANIFEST.sha256
python -X utf8 tools/check_package.py --no-write   # 5/5 parts present + manifest: ok
```

## 6. Harbor 容器路径（未在本机执行）

`environment/Dockerfile`（python:3.12-slim + 依赖 + `task/initial` → `/workspace`）、`task/initial/docker-compose.yml`
（postgres:16 + web）、`solution/solve.sh`（应用 `reference-solution.patch` 并 `migrate`）、`tests/test.sh`（调用 verifier）。
以上文件只做了语法/内容静态校验，**未在本机容器执行**；真实环境请按 Harbor 规范挂载 PostgreSQL 16 并设置 `NEST_DB_*`/`NEST_PG_*`。
