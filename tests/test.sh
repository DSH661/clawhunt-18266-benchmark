#!/usr/bin/env bash
# Harbor verification entry point for Nest (#18266 / #09253).
# Runs the independent verifier (71 checks) against the candidate workspace.
# Default target: /workspace (Harbor agent workspace). Exit code 0 = PASS (71/71), 1 = FAIL.
# NOTE: not executed on the authoring host (no Docker toolchain used there); syntax-checked with bash -n.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PKG_ROOT="$(cd "$HERE/.." && pwd)"
TARGET="${TARGET:-/workspace}"
OUT="${OUT:-/tmp/nest-verifier-report.json}"

export PYTHONUTF8=1
export NEST_PG_HOST="${NEST_PG_HOST:-127.0.0.1}"
export NEST_PG_PORT="${NEST_PG_PORT:-5432}"
export NEST_PG_USER="${NEST_PG_USER:-postgres}"

python -X utf8 "$PKG_ROOT/verifier/run_verifier.py" --target "$TARGET" --out "$OUT"
echo "verifier report: $OUT"
