#!/usr/bin/env python
"""M6 checkpoint — performance indexes, concurrency and the full 71/71 delivery gate."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import run_subset

if __name__ == "__main__":
    ids = ["G", "P", "C", "I", "D", "E", "U", "R", "F"]
    sys.exit(run_subset("solution/reference", ids, expect_pass=ids, title="M6 full 71/71"))
