#!/usr/bin/env python
"""M4 checkpoint — PII at rest/API/log + append-only hash-chained audit (D01-D05, U01-U04; needs event-producing groups G/P/C/E)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import run_subset

if __name__ == "__main__":
    ids = ["G", "P", "C", "E", "D", "U"]
    sys.exit(run_subset("solution/reference", ids, expect_pass=["G", "P", "C", "E", "D", "U"], title="M4 PII + audit chain"))
