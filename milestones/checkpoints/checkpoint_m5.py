#!/usr/bin/env python
"""M5 checkpoint — moderation four-eyes/state machine + data-subject rights (P01-P15 + E01-E04)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import run_subset

if __name__ == "__main__":
    ids = ["P", "E"]
    sys.exit(run_subset("solution/reference", ids, expect_pass=["P", "E"], title="M5 workflow + DSR"))
