#!/usr/bin/env python3
"""Self-check for the #18266 Nest Harbor benchmark package.

Verifies, deterministically and without touching the network:
  [1/5 task]          Harbor task statement, initial workspace, legacy tests frozen 3-way
  [2/5 solution]      reference workspace, patch applies cleanly and reproduces reference
  [3/5 verification]  verifier modules, 71-check reports (initial 18/71 FAIL, reference 71/71 PASS),
                      discrimination (9 shortcut variants + ALT), mutation report (>=12 killed), logs
  [4/5 harbor]        task.toml, instruction.md, environment/, solve.sh, test.sh, milestones(+checkpoints),
                      records (timestamps/waits/tokens), trial, anti-cheat audit, verifier independence
  [5/5 provenance]    LICENSE (MIT + AI grant), SOURCES, THIRD-PARTY, UNIQUENESS, rubric, README, secret scan

Usage:
    python tools/check_package.py             # run checks, write package-report.json (deterministic)
    python tools/check_package.py --no-write  # run checks + verify MANIFEST.sha256, do not write
Exit code 0 only when every check passes (and, with --no-write, the manifest is valid).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_DIRS = {"node_modules", "__pycache__", ".pytest_cache", ".git", ".venv", "venv", ".work", ".tmp", "smoke-out", ".dbg"}
EXCLUDED_FILES = {"MANIFEST.sha256", ".DS_Store", "Thumbs.db"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".db"}

ALL_IDS = (["G%02d" % i for i in range(1, 12)] + ["P%02d" % i for i in range(1, 16)] + ["C%02d" % i for i in range(1, 11)]
           + ["I%02d" % i for i in range(1, 15)] + ["D%02d" % i for i in range(1, 6)] + ["E%02d" % i for i in range(1, 5)]
           + ["U%02d" % i for i in range(1, 5)] + ["R%02d" % i for i in range(1, 4)] + ["F%02d" % i for i in range(1, 6)])

CHECKS = []


def add(part, item, ok, detail=""):
    CHECKS.append({"part": part, "item": item, "ok": bool(ok), "detail": str(detail)[:300]})
    return bool(ok)


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def read(rel):
    p = ROOT / rel
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


def load_json(rel):
    try:
        return json.loads(read(rel))
    except Exception:
        return None


def package_files():
    out = []
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        if any(part in EXCLUDED_DIRS for part in rel.parts[:-1]):
            continue
        if rel.name in EXCLUDED_FILES or rel.suffix.lower() in EXCLUDED_SUFFIXES:
            continue
        out.append(rel)
    return sorted(out, key=lambda r: r.as_posix())


def count_tests(text):
    return len(re.findall(r"^\s+def test_l\d+_", text, flags=re.M))


# --------------------------------------------------------------------------- [1/5 task]
def check_task():
    p = "task"
    task_md = read("task/TASK.md")
    add(p, "TASK.md exists and is substantial", len(task_md) >= 6000, "%d chars" % len(task_md))
    for kw in ("权限矩阵", "哈希链", "PII", "数据主体权利", "check --deploy", "22 条", "四眼", "状态机"):
        add(p, "TASK.md documents: " + kw, kw in task_md)
    add(p, "docs/baseline.md & docs/repro.md exist", len(read("task/docs/baseline.md")) > 800 and len(read("task/docs/repro.md")) > 800)
    add(p, "repro.md states Docker/Harbor not executed on authoring host", "未在本机执行" in read("task/docs/repro.md") and "原生" in read("task/docs/repro.md"))
    init = ROOT / "task" / "initial"
    for rel in ("manage.py", "nest/settings.py", "nest/urls.py", "apps/accounts/models.py", "apps/posts/views.py",
                "apps/reports/views.py", "apps/messages/views.py", "apps/auditlog/models.py", "scripts/seed.py",
                "scripts/ensure_db.py", "requirements.txt", "Dockerfile", "docker-compose.yml", "Makefile"):
        add(p, "initial file present: " + rel, (init / rel).exists())
    # 3-way frozen legacy tests
    a = ROOT / "task/initial/tests/legacy/test_contracts.py"
    b = ROOT / "solution/reference/tests/legacy/test_contracts.py"
    c = ROOT / "verifier/goldens/legacy_test_contracts.py"
    same = a.exists() and b.exists() and c.exists() and sha(a) == sha(b) == sha(c)
    add(p, "legacy test file byte-identical across initial / reference / verifier goldens", same, "22 tests" if same else "hash mismatch")
    add(p, "legacy test file defines exactly 22 tests (L01-L22)", count_tests(read("task/initial/tests/legacy/test_contracts.py")) == 22, str(count_tests(read("task/initial/tests/legacy/test_contracts.py"))))
    # initial really is vulnerable; reference fixes it
    init_perm = read("task/initial/apps/common/permissions.py")
    ref_perm = read("solution/reference/apps/common/permissions.py")
    add(p, "initial trusts X-Admin header; reference does not", "X-Admin" in init_perm and "X-Admin" not in ref_perm)
    add(p, "initial lacks audit chain module; reference has it", not (init / "apps/auditlog/audit.py").exists() and (ROOT / "solution/reference/apps/auditlog/audit.py").exists())
    n_init_0002 = len(list(init.glob("apps/*/migrations/0002_*.py")))
    n_ref_0002 = len(list((ROOT / "solution/reference").glob("apps/*/migrations/0002_*.py")))
    add(p, "initial has no reference 0002 migrations (0 vs 5)", n_init_0002 == 0 and n_ref_0002 == 5, "%d vs %d" % (n_init_0002, n_ref_0002))


# --------------------------------------------------------------------------- [2/5 solution]
def check_solution():
    p = "solution"
    ref = ROOT / "solution" / "reference"
    add(p, "reference workspace present", (ref / "manage.py").exists() and (ref / "nest/settings.py").exists())
    for rel in ("solution/DESIGN.md", "solution/BENCHMARKS.md", "solution/reference-solution.patch"):
        add(p, "file present: " + rel, (ROOT / rel).exists() and (ROOT / rel).stat().st_size > 400)
    patch = ROOT / "solution/reference-solution.patch"
    ptxt = read("solution/reference-solution.patch")
    changed = len(re.findall(r"^diff --git ", ptxt, flags=re.M))
    add(p, "patch touches >= 10 files", changed >= 10, "%d files" % changed)
    add(p, "patch adds encrypted field + audit chain + 0002 migrations", all(k in ptxt for k in ("EncryptedCharField", "def append", "0002_")))
    # apply patch on a temp copy of initial and compare with reference
    ok_apply, detail = False, ""
    try:
        tmp = tempfile.mkdtemp(prefix="nest_patchcheck_")
        work = os.path.join(tmp, "w")
        shutil.copytree(ROOT / "task" / "initial", work, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "logs", "media", ".git"))
        git = shutil.which("git")
        if git and patch.exists():
            r = subprocess.run([git, "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn", str(patch)], cwd=work, capture_output=True, text=True)
            if r.returncode != 0:
                detail = "git apply failed: " + (r.stderr or "")[:120]
            else:
                def tree(root):
                    out = {}
                    for dp, dns, fns in os.walk(root):
                        dns[:] = [d for d in dns if d not in ("__pycache__", ".git", "logs", "media", ".pytest_cache")]
                        for f in fns:
                            if f.endswith(".pyc"):
                                continue
                            fp = os.path.join(dp, f)
                            out[os.path.relpath(fp, root).replace("\\", "/")] = hashlib.sha256(open(fp, "rb").read()).hexdigest()
                    return out
                ta, tb = tree(work), tree(str(ref))
                ok_apply = ta == tb
                detail = "patched files=%d reference files=%d equal=%s" % (len(ta), len(tb), ta == tb)
        else:
            detail = "git not available - skipped apply"
            ok_apply = False
        shutil.rmtree(tmp, ignore_errors=True)
    except Exception as e:
        detail = repr(e)[:150]
    add(p, "patch applies cleanly to task/initial and reproduces solution/reference byte-for-byte", ok_apply, detail)
    add(p, "solve.sh present with git/patch fallback", "git apply" in read("solution/solve.sh") and "patch -p1" in read("solution/solve.sh"))


# --------------------------------------------------------------------------- [3/5 verification]
def _variant_ok(v):
    return isinstance(v, dict) and v.get("ok") is True


def check_verification():
    p = "verification"
    for rel in ("run_verifier.py", "common.py", "actors.py", "check_discrimination.py", "goldens.json",
                "checks_goldens.py", "checks_authz.py", "checks_session.py", "checks_input.py", "checks_pii.py",
                "checks_privacy.py", "checks_audit.py", "checks_regression.py", "checks_perf.py"):
        add(p, "verifier module present: " + rel, (ROOT / "verifier" / rel).exists())
    g = load_json("verifier/goldens.json") or {}
    add(p, "goldens.json holds deterministic seed goldens",
        g.get("public_posts_count") == 19754 and g.get("post_search_count") == 3294 and g.get("report_search_count") == 50
        and g.get("post_300", {}).get("author_id") == 2105 and g.get("post_300", {}).get("comments_visible") == 2
        and g.get("counts", {}).get("accounts_member") == 20000 and g.get("counts", {}).get("posts_post") == 24000, "")
    rep = load_json("verifier/report.json") or {}
    ini = load_json("verifier/initial-report.json") or {}
    add(p, "report.json: reference 71/71 PASS", rep.get("overall") == "PASS" and rep.get("counts", {}).get("total") == 71 and rep.get("counts", {}).get("passed") == 71, str(rep.get("counts")))
    add(p, "initial-report.json: initial 18/71 FAIL (empty submission fails)", ini.get("overall") == "FAIL" and ini.get("counts", {}).get("total") == 71 and ini.get("counts", {}).get("passed") == 18 and ini.get("counts", {}).get("failed") == 53, str(ini.get("counts")))
    rid = [c.get("id") for c in rep.get("checks", [])]
    iid = [c.get("id") for c in ini.get("checks", [])]
    add(p, "both reports contain the complete 71-check ID set", rid == ALL_IDS and iid == ALL_IDS, "%d/%d" % (len(rid), len(iid)))
    add(p, "reports record environment versions (django/drf/psycopg/postgresql)", all(k in (rep.get("environment") or {}) for k in ("django", "djangorestframework", "psycopg", "postgresql")))
    add(p, "initial passes all functional goldens G (11/11) and legacy R (3/3)", all(c["passed"] for c in ini.get("checks", []) if c["id"][0] in ("G", "R")))
    add(p, "initial fails all PII D (5/5), privacy E (4/4), audit U (4/4)", all(not c["passed"] for c in ini.get("checks", []) if c["id"][0] in ("D", "E", "U")))
    disc = load_json("verifier/discrimination-report.json") or {}
    vs = disc.get("variants", [])
    names = [v.get("name") for v in vs]
    add(p, "discrimination overall_ok=true with 10 variants", disc.get("overall_ok") is True and len(vs) == 10 and all(_variant_ok(v) for v in vs), "variants_ok=%s/%s" % (disc.get("variants_ok"), len(vs)))
    add(p, "9 shortcut variants S1-S9 expect FAIL and all hit must_fail", all(v["expect"] == "FAIL" and v["overall"] == "FAIL" and not v.get("must_fail_missing") and v.get("must_fail_hit") for v in vs if v["name"].startswith("S")), str(sorted(n for n in names if n.startswith("S"))))
    add(p, "ALT second correct implementation expects PASS and passes 71/71", any(v["name"].startswith("ALT") and v["expect"] == "PASS" and v["overall"] == "PASS" and v["passed"] == 71 and not v["failed_ids"] for v in vs))
    vdirs = [d.name for d in (ROOT / "verifier" / "variants").iterdir() if d.is_dir()] if (ROOT / "verifier" / "variants").exists() else []
    add(p, "verifier/variants contains 10 variant dirs with variant.json", len(vdirs) == 10 and all((ROOT / "verifier" / "variants" / d / "variant.json").exists() for d in vdirs), str(len(vdirs)))
    mut = load_json("verifier/mutation-report.json") or {}
    add(p, "mutation-report.json: 14 code mutants, all killed, alive=0", mut.get("total") == 14 and mut.get("killed") == 14 and mut.get("alive") == 0, "total=%s killed=%s" % (mut.get("total"), mut.get("killed")))
    add(p, "mutation-report lists per-mutant failing checks", len(mut.get("mutants", [])) == 14 and all(m.get("killed") and m.get("failing_checks") for m in mut.get("mutants", [])))
    logs = ["verifier-initial.log", "verifier-reference.log", "discrimination.log", "mutation.log", "clean-repro.log",
            "check_package.log", "milestones.log", "legacy-tests.log", "trial.log", "patch-apply.log", "bench.log",
            "model-trial.log", "model-trial-verifier.log"]
    for lg in logs:
        fp = ROOT / "logs" / lg
        add(p, "raw log present & non-empty: logs/" + lg, fp.exists() and fp.stat().st_size > 120, "%d bytes" % (fp.stat().st_size if fp.exists() else 0))
    add(p, "logs/verifier-reference.log records 71/71 PASS", "71/71 passed, 0 failed" in read("logs/verifier-reference.log"))
    add(p, "logs/verifier-initial.log records 18/71 PASS, 53 failed", "18/71 passed, 53 failed" in read("logs/verifier-initial.log"))
    add(p, "logs/clean-repro.log ends with clean-repro: OK", "clean-repro: OK" in read("logs/clean-repro.log"))
    add(p, "logs/discrimination.log ends with overall_ok=True", "overall_ok=True" in read("logs/discrimination.log"))
    add(p, "logs/mutation.log ends with killed=14 alive=0", "killed=14" in read("logs/mutation.log") and "alive=0" in read("logs/mutation.log"))
    add(p, "logs/milestones.log shows 7 checkpoints OK", read("logs/milestones.log").count("OK: all expected checks behaved as required") >= 7)


# --------------------------------------------------------------------------- [4/5 harbor]
def check_harbor():
    p = "harbor"
    import tomllib
    try:
        meta = tomllib.loads(read("task.toml"))
    except Exception:
        meta = {}
    add(p, "task.toml parses; task_id=18266; verifier_checks=71", meta.get("metadata", {}).get("task_id") == "18266" and meta.get("metadata", {}).get("verifier_checks") == 71)
    add(p, "task.toml has [metadata]/[verifier]/[agent]/[environment]", all(k in meta for k in ("metadata", "verifier", "agent", "environment")))
    add(p, "instruction.md present & points to TASK.md + verifier", "TASK.md" in read("instruction.md") and "run_verifier.py" in read("instruction.md") and len(read("instruction.md")) > 800)
    add(p, "environment/Dockerfile + README present (states not executed locally)", (ROOT / "environment/Dockerfile").exists() and "未在" in read("environment/README.md"))
    add(p, "tests/test.sh present and invokes verifier", "run_verifier.py" in read("tests/test.sh") and "TARGET" in read("tests/test.sh"))
    bash = shutil.which("bash") or (r"C:\Program Files\Git\bin\bash.exe" if os.path.exists(r"C:\Program Files\Git\bin\bash.exe") else None)
    if bash:
        outs = []
        for rel in ("solution/solve.sh", "tests/test.sh"):
            r = subprocess.run([bash, "-n", str(ROOT / rel)], capture_output=True, text=True)
            outs.append((rel, r.returncode == 0))
        add(p, "bash -n syntax check passes for solve.sh and test.sh", all(ok for _, ok in outs), str(outs))
    else:
        add(p, "solution/solve.sh & tests/test.sh use strict bash mode", "set -euo pipefail" in read("solution/solve.sh") and "set -euo pipefail" in read("tests/test.sh"))
    # milestones
    for rel in ("milestones/milestones.md", "milestones/dag.md", "milestones/checkpoints/_lib.py", "milestones/checkpoints/README.md"):
        add(p, "present: " + rel, (ROOT / rel).exists() and (ROOT / rel).stat().st_size > 200)
    cps = [ROOT / "milestones" / "checkpoints" / ("checkpoint_m%d.py" % i) for i in range(7)]
    add(p, "7 executable checkpoint scripts checkpoint_m0..m6 present & wired to verifier", all(c.exists() and "run_subset" in c.read_text(encoding="utf-8") for c in cps))
    add(p, "milestones.md covers M0-M6 + dependency DAG + pass criteria", all(k in read("milestones/milestones.md") for k in ("M0", "M1", "M2", "M3", "M4", "M5", "M6", "通过标准", "Mermaid")) and "flowchart" in read("milestones/dag.md"))
    add(p, "logs/milestones.log exists (checkpoint run evidence)", (ROOT / "logs/milestones.log").exists())
    # records
    for rel in ("records/timeline.json", "records/timestamps.md", "records/tokens.json", "records/tokens.md", "records/trajectory_template.json"):
        add(p, "present: " + rel, (ROOT / rel).exists() and (ROOT / rel).stat().st_size > 100)
    tl = load_json("records/timeline.json") or {}
    stages = tl.get("stages") or []
    add(p, "timeline.json: >=8 stages with start/end/elapsed and wait fields", len(stages) >= 8 and all(all(k in s for k in ("start_utc", "end_utc", "elapsed_seconds", "wait_seconds")) for s in stages), "%d stages" % len(stages))
    add(p, "timeline records real verifier wait seconds (lockout 3.6s / TTL 2.6s) and pg.lock waits", any(s.get("wait_seconds", 0) >= 3 for s in stages))
    tk = load_json("records/tokens.json") or {}
    add(p, "tokens.json: estimated/actual usage table present", bool(tk.get("stages")) and "method" in tk and bool(tk.get("totals")))
    tt = load_json("records/trajectory_template.json") or {}
    add(p, "trajectory template has stage/timestamps/wait/token fields", all(k in (tt.get("fields") or []) for k in ("stage", "start_utc", "end_utc", "wait_seconds", "tokens_in", "tokens_out", "tool_calls")))
    # trial
    trial = load_json("trial/trial.json") or {}
    add(p, "trial: TRIAL.md + trial.json present", (ROOT / "trial/TRIAL.md").exists() and (ROOT / "trial/trial.json").exists())
    tr = trial.get("runs") or []
    add(p, "trial covers empty(initial FAIL), partial(FAIL), full reference(PASS)", any(r.get("label", "").startswith("empty") and r.get("overall") == "FAIL" for r in tr) and any(r.get("label", "").startswith("partial") and r.get("overall") == "FAIL" for r in tr) and any(r.get("label", "").startswith("full") and r.get("overall") == "PASS" and r.get("passed") == 71 for r in tr), str([(r.get("label"), r.get("passed"), r.get("overall")) for r in tr]))
    add(p, "trial records timestamps, wait seconds, tokens and failure points", all(any(k in r for k in ("started_utc", "ended_utc", "tokens_estimated", "tokens_actual")) for r in tr) and bool(trial.get("failure_points")))
    mt = trial.get("model_trial") or {}
    add(p, "trial records the independent model trial (session id, model, verdict)", bool(mt.get("session_id")) and bool(mt.get("overall")) and bool(mt.get("model")), str(mt.get("overall")))
    for rel in ("trial/model-trial/README.md", "trial/model-trial/prompt.txt", "trial/model-trial/transcript.json",
                "trial/model-trial/process.md", "trial/model-trial/session-meta.json", "trial/model-trial/diff.patch",
                "trial/model-trial/verifier-report.json", "trial/model-trial/safety-scan.json"):
        add(p, "model-trial artifact present: " + rel, (ROOT / rel).exists() and (ROOT / rel).stat().st_size > 100)
    # anti-cheat audit
    ac = load_json("audit/anti_cheat_checks.json") or {}
    items = ac.get("checks") or []
    add(p, "audit/ANTI_CHEAT.md + anti_cheat_checks.json present", (ROOT / "audit/ANTI_CHEAT.md").exists() and len(items) >= 8, "%d checks" % len(items))
    add(p, "anti-cheat: every check has evidence and passes", len(items) >= 8 and all(i.get("status") == "pass" and i.get("evidence") for i in items), "%d checks" % len(items))
    # verifier independence: never imports the target project
    bad = []
    for f in (ROOT / "verifier").glob("*.py"):
        t = f.read_text(encoding="utf-8", errors="replace")
        if re.search(r"^\s*(from\s+apps(\.|\s)|import\s+apps(\.|\s))", t, flags=re.M) or re.search(r"^\s*(from|import)\s+nest(\.|\s|$)", t, flags=re.M):
            bad.append(f.name)
    add(p, "verifier never imports target project (apps.* / nest)", not bad, str(bad))


# --------------------------------------------------------------------------- [5/5 provenance]
def check_provenance():
    p = "provenance"
    lic = read("LICENSE")
    add(p, "LICENSE is MIT", "MIT License" in lic and "Permission is hereby granted" in lic)
    add(p, "LICENSE explicitly grants AI training/evaluation/modification (EN + ZH)", all(k in lic for k in ("training", "evaluation", "modify", "训练", "评测", "改写")))
    src = read("SOURCES.md")
    add(p, "SOURCES.md: original + synthetic data + no real data/PII + MIT", all(k in src for k in ("原创", "合成", "PII", "MIT", "无真实")))
    add(p, "THIRD-PARTY.md lists Django/DRF/psycopg and no bundled third-party code", "Django" in read("THIRD-PARTY.md") and "psycopg" in read("THIRD-PARTY.md") and "无" in read("THIRD-PARTY.md"))
    add(p, "UNIQUENESS.md present (>= 800 chars)", len(read("UNIQUENESS.md")) >= 800)
    rub = load_json("rubric.json") or {}
    items = rub.get("criteria") or rub.get("items") or []
    add(p, "rubric.json parses and covers the 6 Harbor acceptance criteria / 100 points", len(items) >= 6 and (rub.get("total_points") == 100 or rub.get("total") == 100), "%d items" % len(items))
    add(p, "rubric.md present and maps criteria to evidence", len(read("rubric.md")) > 600 and "验收" in read("rubric.md"))
    rd = read("README.md")
    add(p, "README.md documents 71/71, initial score, Harbor layout, check_package", all(k in rd for k in ("71/71", "18/71", "task.toml", "check_package")))
    # secret / credential / junk scan over package text files (excluding logs which are raw output)
    secrets = []
    pats = {
        "private_key": re.compile(r"BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY"),
        "github_token": re.compile(r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"),
        "openai_sk": re.compile(r"\bsk-[A-Za-z0-9]{20,}"),
        "aws": re.compile(r"AKIA[0-9A-Z]{16}"),
        "bearer_literal": re.compile(r"Bearer\s+[A-Za-z0-9\-_\.]{30,}"),
    }
    files = package_files()
    add(p, "package file count in sane range (110..320) and no file > 2 MB", 110 <= len(files) <= 320 and all((ROOT / f).stat().st_size <= 2 * 1024 * 1024 for f in files), "%d files" % len(files))
    for f in files:
        if f.parts[0] in ("logs",) or f.suffix.lower() in (".png", ".jpg"):
            continue
        t = (ROOT / f).read_text(encoding="utf-8", errors="replace")
        for name, rx in pats.items():
            if rx.search(t):
                secrets.append((f.as_posix(), name))
    add(p, "no private keys / API tokens / literal bearer secrets in package text files", not secrets, str(secrets[:3]))
    # no references to local absolute paths in task/instruction/README/rubric/trial (logs & records may quote real commands)
    abs_hits = []
    for f in files:
        if f.parts[0] in ("logs", "records", "trial") or f.suffix.lower() in (".png",):
            continue
        t = (ROOT / f).read_text(encoding="utf-8", errors="replace")
        if re.search(r"[A-Za-z]:" + r"[\\/]+Users|" + "/home/[a-z]+/", t):
            abs_hits.append(f.as_posix())
    add(p, "task/instruction/README/solution/verifier contain no authoring-host absolute paths", not abs_hits, str(abs_hits[:4]))


def manifest_check():
    mpath = ROOT / "MANIFEST.sha256"
    if not mpath.exists():
        return False, "missing MANIFEST.sha256"
    recorded = {}
    for ln in mpath.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            h, rel = ln.split("  ", 1)
            recorded[rel.strip()] = h.strip().lower()
    actual = {rel.as_posix(): sha(ROOT / rel) for rel in package_files()}
    missing = sorted(set(recorded) - set(actual))
    extra = sorted(set(actual) - set(recorded))
    mismatched = sorted(k for k in set(recorded) & set(actual) if recorded[k] != actual[k])
    ok = not missing and not extra and not mismatched
    msg = "manifest: %s (%d files, %d missing, %d extra, %d mismatched)" % ("ok" if ok else "MISMATCH", len(recorded), len(missing), len(extra), len(mismatched))
    return ok, msg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args()
    check_task()
    check_solution()
    check_verification()
    check_harbor()
    check_provenance()
    parts = ["task", "solution", "verification", "harbor", "provenance"]
    labels = {"task": "[1/5 task] Harbor 任务说明、initial workspace、冻结契约测试",
              "solution": "[2/5 solution] 参考解、patch 可应用、solve.sh",
              "verification": "[3/5 verification] 独立 verifier 71 项、18/71 vs 71/71、判别度 S1-S9+ALT、变异 14、原始日志",
              "harbor": "[4/5 harbor] task.toml/instruction/environment/solve/test、里程碑+检查点、时间戳/等待/token、试做、反作弊审计",
              "provenance": "[5/5 provenance] LICENSE(MIT+AI)、SOURCES、THIRD-PARTY、UNIQUENESS、rubric、README、敏感信息扫描"}
    parts_ok = 0
    for part in parts:
        items = [c for c in CHECKS if c["part"] == part]
        good = sum(1 for c in items if c["ok"])
        ok = good == len(items)
        parts_ok += 1 if ok else 0
        print("%s: %d/%d checks %s" % (labels[part], good, len(items), "OK" if ok else "FAIL"))
        for c in items:
            if not c["ok"]:
                print("    - FAIL: %s%s" % (c["item"], (" :: " + c["detail"]) if c["detail"] else ""))
    total = len(CHECKS)
    passed = sum(1 for c in CHECKS if c["ok"])
    print("%d/5 parts present (%d/%d checks passed)" % (parts_ok, passed, total))
    report = {
        "package": "Nest Harbor benchmark package #18266 / source order #09253",
        "policy_version": "nest-package-check-v1",
        "parts_total": 5, "parts_present": parts_ok,
        "checks_total": total, "checks_passed": passed,
        "parts": {part: {"checks": len([c for c in CHECKS if c["part"] == part]), "passed": sum(1 for c in CHECKS if c["part"] == part and c["ok"])} for part in parts},
        "checks": CHECKS,
    }
    if not args.no_write:
        (ROOT / "package-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print("wrote package-report.json")
        return 0 if parts_ok == 5 else 1
    ok, msg = manifest_check()
    print(msg)
    return 0 if (parts_ok == 5 and ok) else 1


if __name__ == "__main__":
    sys.exit(main())
