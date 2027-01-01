# Nest — 社交内容社区（initial workspace）

Django 5.2 + DRF 3.18 + psycopg 3 + PostgreSQL 16 的合成社交内容社区：
成员账号与会话、帖子/评论/关注/信息流、举报与审核、举报附件、私信、审计日志与管理接口。
本目录是 **initial workspace**（带缺陷的起点），`solution/reference` 是修复后的参考实现。

## 快速开始（原生 PostgreSQL 16，本机实测路径）

```powershell
$env:PYTHONUTF8 = "1"
$py = "python"
# 1. 指向可用的 PostgreSQL 16 实例（本机 127.0.0.1:54330，trust）
$env:NEST_DB_HOST = "127.0.0.1"; $env:NEST_DB_PORT = "54330"
$env:NEST_DB_USER = "postgres"; $env:NEST_DB_NAME = "nest_dev"
$env:NEST_SECRET_KEY = "local-dev-secret-key-0123456789abcdef0123456789abcdef"
& $py -X utf8 manage.py migrate --noinput
& $py -X utf8 scripts/seed.py            # 固定种子：20000 会员 / 24000 帖子 / 48000 评论 / 40000 关注 / 6000 举报 / 30000 私信
& $py -X utf8 manage.py test tests.legacy -v 1   # 22 条既有契约测试
& $py -X utf8 manage.py runserver 127.0.0.1:8000 --noreload
```

环境变量：`NEST_DB_NAME/DB_HOST/DB_PORT/DB_USER/DB_PASSWORD`、`NEST_DEBUG`、
`NEST_SECRET_KEY`、`NEST_ALLOWED_HOSTS`、`NEST_LOG_FILE`、`NEST_MEDIA_ROOT`、
`NEST_TOKEN_TTL_SECONDS`、`NEST_MAX_LOGIN_FAILURES`、`NEST_LOCKOUT_SECONDS`、
`NEST_MAX_UPLOAD_BYTES`、`NEST_ALLOWED_ORIGINS`、`NEST_FORCE_HTTPS`。

`Dockerfile` / `docker-compose.yml` / `Makefile` 仅作参考（造题机无 Docker/make，未在本机执行）。
完整任务与契约见 `task/TASK.md`、`docs/baseline.md`、`docs/repro.md`。
