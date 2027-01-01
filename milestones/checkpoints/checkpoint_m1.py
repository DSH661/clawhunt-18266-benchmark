#!/usr/bin/env python
"""M1 checkpoint — RBAC, object-level ownership, moderation workflow (P01-P15 must all pass on reference)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import run_subset

if __name__ == "__main__":
    ids = ["P%02d" % i for i in range(1, 16)]
    sys.exit(run_subset("solution/reference", ids, expect_pass=ids, title="M1 authz/RBAC/IDOR"))
