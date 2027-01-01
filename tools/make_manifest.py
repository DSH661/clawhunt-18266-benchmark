#!/usr/bin/env python3
"""Regenerate MANIFEST.sha256 for the #18266 Nest Harbor benchmark package (deterministic, sorted).

Covers every regular file in the package except MANIFEST.sha256 itself and build junk
(node_modules/, __pycache__/, .pytest_cache/, .git/, .work/, .tmp/, smoke-out/, *.pyc, *.pyo, *.db,
.DS_Store, Thumbs.db). package-report.json and logs/ ARE covered, so the intended order is:

    1. python verifier/run_verifier.py --target task/initial      --out verifier/initial-report.json
       python verifier/run_verifier.py --target solution/reference --out verifier/report.json
    2. python verifier/check_discrimination.py
    3. python tools/mutate_tests.py
    4. python tools/check_package.py            (writes package-report.json, deterministic)
    5. python tools/make_manifest.py            (writes MANIFEST.sha256)
    6. python tools/check_package.py --no-write (re-verifies all checks + manifest)

Line format: "<sha256>  <posix-relative-path>\\n", sorted by relative path.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_NAME = "MANIFEST.sha256"
EXCLUDED_DIRS = {"node_modules", "__pycache__", ".pytest_cache", ".git", ".venv", "venv", ".work", ".tmp", "smoke-out", ".dbg"}
EXCLUDED_FILES = {MANIFEST_NAME, ".DS_Store", "Thumbs.db"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".db"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_excluded(rel: Path) -> bool:
    if any(part in EXCLUDED_DIRS for part in rel.parts[:-1]):
        return True
    if rel.name in EXCLUDED_FILES:
        return True
    if rel.suffix.lower() in EXCLUDED_SUFFIXES:
        return True
    return False


def package_files():
    out = []
    for p in ROOT.rglob("*"):
        if p.is_file():
            rel = p.relative_to(ROOT)
            if not is_excluded(rel):
                out.append(rel)
    return sorted(out, key=lambda r: r.as_posix())


def compute_lines():
    lines = []
    for rel in package_files():
        lines.append("%s  %s" % (sha256_file(ROOT / rel), rel.as_posix()))
    return lines


def check_manifest():
    mpath = ROOT / MANIFEST_NAME
    if not mpath.exists():
        return False, "missing MANIFEST.sha256", {}
    recorded = {}
    for ln in mpath.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        digest, rel = ln.split("  ", 1)
        recorded[rel.strip()] = digest.strip().lower()
    actual = {rel.as_posix(): sha256_file(ROOT / rel) for rel in package_files()}
    missing = sorted(set(recorded) - set(actual))
    extra = sorted(set(actual) - set(recorded))
    mismatched = sorted(k for k in set(recorded) & set(actual) if recorded[k] != actual[k])
    ok = not missing and not extra and not mismatched
    return ok, "files=%d missing=%d extra=%d mismatched=%d" % (len(recorded), len(missing), len(extra), len(mismatched)), {"missing": missing, "extra": extra, "mismatched": mismatched}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        ok, msg, _ = check_manifest()
        print(("manifest: ok (%s)" % msg) if ok else ("manifest: MISMATCH (%s)" % msg))
        return 0 if ok else 1
    lines = compute_lines()
    (ROOT / MANIFEST_NAME).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("wrote MANIFEST.sha256 with %d files" % len(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
