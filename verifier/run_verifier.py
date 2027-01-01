#!/usr/bin/env python
"""Independent verifier for the Nest social-content security-hardening Harbor task (#18266 / source order #09253).

Usage:
    python verifier/run_verifier.py --target solution/reference --out verifier/report.json
    python verifier/run_verifier.py --target task/initial      --out verifier/initial-report.json
    python verifier/run_verifier.py --target solution/reference --only P,C --no-out

Design:
  * never imports the target project; the target is copied to a throw-away directory;
  * a throw-away PostgreSQL 16 database is created, `manage.py migrate` + `scripts/seed.py`
    are executed as subprocesses, the target's own `runserver` is started on a free port;
  * every check talks to the target through HTTP, the verifier's own psycopg connection or
    the PostgreSQL statement log;
  * 71 checks in 9 groups (G goldens, P authz, C credentials/sessions, I input/transport,
    D PII, E privacy/DSR, U audit, R regression, F performance/concurrency).
"""
import argparse
import datetime
import importlib.metadata
import json
import os
import platform
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import psycopg  # noqa: E402

from common import POLICY_VERSION, TargetContext  # noqa: E402
import checks_audit  # noqa: E402
import checks_authz  # noqa: E402
import checks_goldens  # noqa: E402
import checks_input  # noqa: E402
import checks_perf  # noqa: E402
import checks_pii  # noqa: E402
import checks_privacy  # noqa: E402
import checks_regression  # noqa: E402
import checks_session  # noqa: E402

MODULES = [
    ("G", "goldens/functional", checks_goldens),
    ("P", "authz/RBAC/IDOR", checks_authz),
    ("C", "credentials/sessions", checks_session),
    ("I", "input/transport", checks_input),
    ("D", "PII at rest/API/log", checks_pii),
    ("E", "privacy/DSR", checks_privacy),
    ("U", "audit chain", checks_audit),
    ("R", "regression", checks_regression),
    ("F", "performance/concurrency", checks_perf),
]


def _label_for(target):
    abs_target = os.path.abspath(target)
    try:
        rel = os.path.relpath(abs_target, PKG_ROOT).replace("\\", "/")
        if not rel.startswith(".."):
            return rel
    except ValueError:
        pass
    return abs_target


def _pg_version(ctx):
    try:
        return ctx.scalar("SHOW server_version")
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser(description="Nest independent verifier")
    ap.add_argument("--target", required=True, help="target workspace directory (task/initial or solution/reference)")
    ap.add_argument("--out", default="", help="write JSON report to this path (skipped with --no-out)")
    ap.add_argument("--no-out", action="store_true", help="do not write a report file (stdout summary only)")
    ap.add_argument("--label", default="", help="override the target label recorded in the report")
    ap.add_argument("--only", default="", help="comma separated check ids or group letters to keep in the report (e.g. G,P01,P02)")
    ap.add_argument("--keep", action="store_true", help="keep the throw-away workspace/DB for debugging")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    only = [x.strip().upper() for x in args.only.split(",") if x.strip()]
    needed_groups = set(o[0] for o in only if o) if only else None
    t0 = time.time()
    label = args.label or _label_for(args.target)
    ctx = TargetContext(args.target, label=label, keep=args.keep)
    all_checks = []
    fatal = None
    try:
        ctx.setup()
        for letter, title, mod in MODULES:
            if needed_groups is not None and letter not in needed_groups:
                continue
            try:
                got = mod.run(ctx)
            except Exception as e:  # a crashing module = every check it owns is missing; record fatal
                got = []
                fatal = "module %s crashed: %r" % (letter, e)
                if not args.quiet:
                    import traceback
                    print("  module %s crashed: %r" % (letter, e), file=sys.stderr)
                    traceback.print_exc(file=sys.stderr)
            for c in got:
                c["group"] = c.get("group") or letter
            all_checks.extend(got)
        _order = ["G", "P", "C", "I", "D", "E", "U", "R", "F"]
        all_checks.sort(key=lambda c: (_order.index(c["id"][0]), c["id"]))
        pg_ver = _pg_version(ctx)
        setup_seconds = ctx.meta.get("setup_seconds")
    finally:
        try:
            ctx.teardown()
        except Exception:
            pass

    if only:
        def keep(cid):
            return any(cid == o or cid.startswith(o) or cid[0] == o for o in only)
        selected = [c for c in all_checks if keep(c["id"])]
    else:
        selected = all_checks

    by_group = {}
    for c in selected:
        g = by_group.setdefault(c["group"], {"total": 0, "passed": 0, "failed": 0})
        g["total"] += 1
        g["passed" if c["passed"] else "failed"] += 1
    total = len(selected)
    passed = sum(1 for c in selected if c["passed"])
    failed = total - passed
    report = {
        "policy_version": POLICY_VERSION,
        "target": label,
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overall": "PASS" if (failed == 0 and total > 0) else "FAIL",
        "counts": {"total": total, "passed": passed, "failed": failed, "by_group": by_group},
        "groups": {letter: {"title": title, **by_group.get(letter, {"total": 0, "passed": 0, "failed": 0})} for letter, title, _ in MODULES},
        "environment": {
            "python": platform.python_version(), "os": platform.platform(),
            "django": importlib.metadata.version("Django"), "djangorestframework": importlib.metadata.version("djangorestframework"),
            "psycopg": psycopg.__version__, "postgresql": pg_ver,
            "seed": "20260101 (20000 members / 24000 posts / 48000 comments / 40000 follows / 6000 reports / 30000 messages)",
        },
        "elapsed_seconds": round(time.time() - t0, 2),
        "setup_seconds": setup_seconds,
        "fatal": fatal,
        "checks": selected,
    }
    if not args.quiet:
        for letter, title, _ in MODULES:
            g = by_group.get(letter)
            if g:
                print("[{}] {}: {}/{} passed".format(letter, title, g["passed"], g["total"]))
        for c in selected:
            mark = "PASS" if c["passed"] else "FAIL"
            if not c["passed"]:
                print("  {} {} {} :: {}".format(mark, c["id"], c["name"][:60], c["detail"][:160]))
        print("TOTAL {}/{} passed, {} failed ({} checks) in {:.1f}s -> {}".format(passed, total, failed, total, time.time() - t0, report["overall"]))
    if not args.no_out and args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)
            f.write("\n")
    return 0 if report["overall"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
