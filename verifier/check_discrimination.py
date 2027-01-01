#!/usr/bin/env python
"""Discrimination runner for Nest (#18266 / #09253).

For every directory under verifier/variants/ (each holding a variant.json):
  1. copy the base workspace (task/initial or solution/reference) to a temp dir;
  2. overlay files from <variant>/files/ (if any) and apply textual replacements;
  3. run the official independent verifier (verifier/run_verifier.py) on the mutated copy;
  4. evaluate: expect FAIL -> every id in must_fail must FAIL; expect PASS -> all 71 checks pass.

Writes verifier/discrimination-report.json and exits non-zero on any mismatch.
"""
import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
VERIFIER = os.path.join(HERE, "run_verifier.py")
VARIANTS_DIR = os.path.join(HERE, "variants")
BASES = {"initial": os.path.join(PKG, "task", "initial"), "reference": os.path.join(PKG, "solution", "reference")}


def copy_workspace(src, dst):
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "logs", "media", ".pytest_cache", ".work", ".git", "node_modules"))


def apply_overlay(target_dir, files_dir, replacements=None, deletes=None):
    """Overlay files, textual replacements and deletions on a copied workspace. Returns notes."""
    notes = []
    if files_dir and os.path.isdir(files_dir):
        for root, dirs, files in os.walk(files_dir):
            dirs[:] = [d for d in dirs if d not in ("__pycache__",)]
            for f in files:
                src = os.path.join(root, f)
                rel = os.path.relpath(src, files_dir)
                dst = os.path.join(target_dir, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(src, dst)
                notes.append("overlay:" + rel.replace("\\", "/"))
    for rep in (replacements or []):
        rel = rep["file"]
        path = os.path.join(target_dir, rel.replace("/", os.sep))
        text = open(path, encoding="utf-8").read()
        old, new = rep["old"], rep.get("new", "")
        if old not in text:
            raise RuntimeError("replacement target not found in %s: %r" % (rel, old[:70]))
        text = text.replace(old, new)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        notes.append("replace:" + rel)
    for rel in (deletes or []):
        path = os.path.join(target_dir, rel.replace("/", os.sep))
        if os.path.exists(path):
            os.remove(path)
            notes.append("delete:" + rel)
    return notes


def run_verifier(target_dir, label, out_path, timeout=1500):
    t0 = time.time()
    cmd = [sys.executable, "-X", "utf8", VERIFIER, "--target", target_dir, "--label", label, "--out", out_path, "--quiet"]
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    r = subprocess.run(cmd, cwd=PKG, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    report = None
    if os.path.exists(out_path):
        try:
            report = json.load(open(out_path, encoding="utf-8"))
        except Exception:
            report = None
    return {"returncode": r.returncode, "elapsed_seconds": round(time.time() - t0, 1), "report": report,
            "stderr_tail": (r.stderr or "")[-300:]}


def evaluate(report, expect, must_fail):
    total = report["counts"]["total"]
    passed = report["counts"]["passed"]
    failed_ids = [c["id"] for c in report["checks"] if not c["passed"]]
    if expect == "PASS":
        ok = report["overall"] == "PASS" and failed_ids == []
        return {"ok": ok, "failed_ids": failed_ids, "must_fail": [], "must_fail_hit": [], "must_fail_missing": [], "passed": passed, "total": total}
    hit = [x for x in must_fail if x in failed_ids]
    missing = [x for x in must_fail if x not in failed_ids]
    ok = report["overall"] == "FAIL" and not missing
    return {"ok": ok, "failed_ids": failed_ids, "must_fail": must_fail, "must_fail_hit": hit, "must_fail_missing": missing, "passed": passed, "total": total}


def run_variant(variant_dir, keep=False, timeout=1500):
    meta = json.load(open(os.path.join(variant_dir, "variant.json"), encoding="utf-8"))
    name = meta.get("name") or os.path.basename(variant_dir)
    base_dir = BASES[meta.get("base", "reference")]
    tmp = tempfile.mkdtemp(prefix="nestvar_" + name.replace("/", "_")[:20] + "_")
    work = os.path.join(tmp, "workspace")
    try:
        copy_workspace(base_dir, work)
        files_dir = os.path.join(variant_dir, "files")
        notes = apply_overlay(work, files_dir, meta.get("replacements"), meta.get("delete"))
        label = "verifier/variants/" + name
        res = run_verifier(work, label, os.path.join(tmp, "report.json"), timeout=timeout)
        rep = res["report"]
        if rep is None:
            return {"name": name, "expect": meta.get("expect"), "ok": False, "error": "no report", "stderr_tail": res["stderr_tail"], "elapsed_seconds": res["elapsed_seconds"]}
        ev = evaluate(rep, meta.get("expect", "FAIL"), meta.get("must_fail") or [])
        out = {"name": name, "description": meta.get("description", ""), "base": meta.get("base", "reference"),
               "expect": meta.get("expect", "FAIL"), "mutations": notes, **ev,
               "overall": rep["overall"], "elapsed_seconds": res["elapsed_seconds"]}
        return out
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "discrimination-report.json"))
    ap.add_argument("--only", default="", help="comma separated variant names")
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    only = [x.strip() for x in args.only.split(",") if x.strip()]
    t0 = time.time()
    results = []
    if not os.path.isdir(VARIANTS_DIR):
        print("no variants dir:", VARIANTS_DIR)
        return 1
    names = sorted(d for d in os.listdir(VARIANTS_DIR) if os.path.isdir(os.path.join(VARIANTS_DIR, d)) and os.path.exists(os.path.join(VARIANTS_DIR, d, "variant.json")))
    for name in names:
        if only and name not in only:
            continue
        vd = os.path.join(VARIANTS_DIR, name)
        meta = json.load(open(os.path.join(vd, "variant.json"), encoding="utf-8"))
        print("running variant %s (base=%s expect=%s) ..." % (name, meta.get("base"), meta.get("expect")), flush=True)
        res = run_variant(vd, keep=args.keep)
        results.append(res)
        print("  -> ok=%s overall=%s passed=%s/%s failed=%s%s%s" % (
            res.get("ok"), res.get("overall"), res.get("passed"), res.get("total"), len(res.get("failed_ids") or []),
            (" missing_must_fail=" + str(res.get("must_fail_missing"))) if res.get("must_fail_missing") else "",
            (" error=" + str(res.get("error"))) if res.get("error") else ""), flush=True)
    overall = bool(results) and all(r.get("ok") for r in results)
    out = {
        "policy_version": "nest-discrimination-v1",
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "verifier_checks": results[0]["total"] if results and results[0].get("total") else None,
        "variants_total": len(results),
        "variants_ok": sum(1 for r in results if r.get("ok")),
        "overall_ok": overall,
        "elapsed_seconds": round(time.time() - t0, 1),
        "variants": results,
    }
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print("DISCRIMINATION overall_ok=%s (%s/%s variants ok) in %.1fs -> %s" % (overall, out["variants_ok"], len(results), out["elapsed_seconds"], args.out), flush=True)
    return 0 if overall else 1


if __name__ == "__main__":
    sys.exit(main())
