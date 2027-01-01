#!/usr/bin/env python
"""M0 checkpoint — baseline reproduction on task/initial.

Expected: functional goldens (G01-G11), legacy regression (R01-R03) and F01 pass,
while IDOR (P01), admin spoof (P04), md5 (C01), PII plaintext (D01) and the feed N+1 SQL budget (F02) FAIL
on the untouched initial workspace.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import run_subset

if __name__ == "__main__":
    ids = ["G", "R", "F01", "F02", "P01", "P04", "C01", "D01"]
    sys.exit(run_subset("task/initial", ids, expect_pass=["G", "R", "F01"], expect_fail=["P01", "P04", "C01", "D01", "F02"], title="M0 baseline"))
