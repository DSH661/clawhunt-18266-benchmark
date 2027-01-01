# -*- coding: utf-8 -*-
"""Shared helper for milestone checkpoint scripts (real verifier runs, subset assertions)."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.abspath(os.path.join(HERE, "..", ".."))
VERIFIER = os.path.join(PKG, "verifier", "run_verifier.py")


def run_subset(default_target, default_ids, expect_pass, expect_fail=None, title="checkpoint"):
    ap = argparse.ArgumentParser(description=title)
    ap.add_argument("--target", default="", help="workspace dir (default: %s)" % default_target)
    ap.add_argument("--out", default="", help="optional path to save the subset report JSON")
    args = ap.parse_args()
    target = args.target or os.path.join(PKG, default_target)
    ids = list(default_ids)
    expect_fail = expect_fail or []
    for extra in expect_fail:
        if extra not in ids:
            ids.append(extra)
    # Cross-group state prerequisites: the verifier's G checks create posts/reports and the
    # P checks create messages/comments that later checks reuse; always include G and P in the
    # executed subset (their results are only asserted when listed in expect_pass/expect_fail).
    for pre in ("G", "P"):
        if pre not in ids and not any(str(x).startswith(pre) for x in ids):
            ids.append(pre)
    tmp = tempfile.mktemp(prefix="nestckpt_", suffix=".json")
    cmd = [sys.executable, "-X", "utf8", VERIFIER, "--target", target, "--out", tmp, "--quiet", "--only", ",".join(ids)]
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    t0 = time.time()
    r = subprocess.run(cmd, cwd=PKG, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1500)
    rep = None
    if os.path.exists(tmp):
        try:
            rep = json.load(open(tmp, encoding="utf-8"))
        except Exception:
            rep = None
        try:
            os.remove(tmp)
        except OSError:
            pass
    elapsed = round(time.time() - t0, 1)
    if rep is None:
        print("[%s] ERROR: verifier produced no report (exit=%s)" % (title, r.returncode))
        print((r.stdout or "")[-600:] + (r.stderr or "")[-600:])
        return 1
    by_id = {c["id"]: c for c in rep["checks"]}

    def matched(cid):
        """A single letter (e.g. 'G') asserts the whole group; otherwise the exact check id."""
        if len(cid) == 1:
            return [k for k in by_id if k.startswith(cid)]
        return [cid] if cid in by_id else []

    problems = []
    for cid in expect_pass:
        ks = matched(cid)
        if not ks:
            problems.append("%s missing" % cid)
        for k in ks:
            if not by_id[k]["passed"]:
                problems.append("%s FAIL (%s)" % (k, by_id[k]["detail"][:140]))
    for cid in expect_fail:
        ks = matched(cid)
        if not ks:
            problems.append("%s missing" % cid)
        for k in ks:
            if by_id[k]["passed"]:
                problems.append("%s unexpectedly PASS" % k)
    ok = not problems
    print("[%s] target=%s | %d checks asserted (%d pass, %d expected-fail) | verifier exit=%s | %.1fs" % (
        title, rep.get("target"), len(expect_pass) + len(expect_fail), len(expect_pass), len(expect_fail), r.returncode, elapsed))
    print("  report overall (subset): %s %s/%s" % (rep["overall"], rep["counts"]["passed"], rep["counts"]["total"]))
    if problems:
        print("  PROBLEMS:")
        for p in problems[:12]:
            print("   -", p)
    else:
        print("  OK: all expected checks behaved as required")
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            json.dump(rep, f, ensure_ascii=False, indent=1)
    return 0 if ok else 1
