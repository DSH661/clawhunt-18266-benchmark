# environment/ — Harbor 环境说明

- `Dockerfile`：构建 agent 工作镜像（`python:3.12-slim` + 依赖 + `task/initial` 复制到 `/workspace`）。
  需要旁挂一个 PostgreSQL 16 服务（`docker-compose.yml` 见 `task/initial/`，服务名 `db`）。
- 本机（造题机）**没有 Docker**：本目录的 Dockerfile 与 `solution/solve.sh`、`tests/test.sh` 未在容器里执行，
  只做了静态校验（`bash -n`）；全部实测证据来自原生 PostgreSQL 16.10 + Python 3.12（见 `task/docs/repro.md`、`logs/`）。
- 判分：`tests/test.sh` 默认对 `/workspace` 运行 `verifier/run_verifier.py`（也会在独立临时目录 + 全新数据库里执行，不改动 `/workspace`）。
- 环境变量：`NEST_DB_NAME/DB_HOST/DB_PORT/DB_USER/DB_PASSWORD`、`NEST_SECRET_KEY`、`NEST_DEBUG`、`NEST_ALLOWED_HOSTS`、
  `NEST_LOG_FILE`、`NEST_MEDIA_ROOT`、`NEST_TOKEN_TTL_SECONDS`、`NEST_MAX_LOGIN_FAILURES`、`NEST_LOCKOUT_SECONDS`、
  `NEST_MAX_UPLOAD_BYTES`、`NEST_ALLOWED_ORIGINS`、`NEST_FORCE_HTTPS`。
- 判分器连接 PostgreSQL 的服务端配置由 `NEST_PG_HOST`、`NEST_PG_PORT`、`NEST_PG_USER` 控制（默认 `127.0.0.1:54329`，trust）。
