#!/usr/bin/env python
"""M3 checkpoint — input & transport hardening (I01-I14 must all pass)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import run_subset

if __name__ == "__main__":
    ids = ["I%02d" % i for i in range(1, 15)]
    sys.exit(run_subset("solution/reference", ids, expect_pass=ids, title="M3 input/transport"))
