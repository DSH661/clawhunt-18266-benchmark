#!/usr/bin/env python
"""M2 checkpoint — credentials, password hashing, lockout, tokens, rotation (C01-C10 must all pass)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import run_subset

if __name__ == "__main__":
    ids = ["C%02d" % i for i in range(1, 11)]
    sys.exit(run_subset("solution/reference", ids, expect_pass=ids, title="M2 credentials/sessions"))
