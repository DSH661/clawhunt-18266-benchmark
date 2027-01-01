#!/usr/bin/env bash
# Helper to start a local PostgreSQL 16 cluster for native reproduction (POSIX).
# Usage: PGBIN=/path/to/pgsql/bin PGDATA=/path/to/pgdata PORT=54330 ./scripts/native_pg.sh
# NOTE: not executed on the Windows authoring host (no bash toolchain used for tests).
set -euo pipefail
PGBIN="${PGBIN:-pg_config --bindir 2>/dev/null || echo /usr/lib/postgresql/16/bin}"
PGBIN=$(eval "$PGBIN")
PGDATA="${PGDATA:-./.pgdata}"
PORT="${PORT:-54330}"
if [ ! -f "$PGDATA/PG_VERSION" ]; then
  "$PGBIN/initdb" -D "$PGDATA" -U postgres -A trust --encoding=UTF8 >/dev/null
fi
"$PGBIN/pg_ctl" -D "$PGDATA" -l "$PGDATA/server.log" -o "-p $PORT -c listen_addresses=127.0.0.1 -c log_statement=all" start
"$PGBIN/pg_isready" -h 127.0.0.1 -p "$PORT" -U postgres
echo "PostgreSQL 16 listening on 127.0.0.1:$PORT (trust)"
