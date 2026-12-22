#!/usr/bin/env python3
"""Run the experimental sandbox prototype tests under `make check`.

Integration tests skip when bwrap, user namespaces, libseccomp, a delegated
cgroup v2 subtree, or the SnugPy runtime (SNUGPY_HOME) are unavailable.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmarks" / "monty_agent" / "sandbox"))

from test_sandbox import SandboxControlTests, SandboxUnitTests  # noqa: E402

__all__ = ["SandboxControlTests", "SandboxUnitTests"]

if __name__ == "__main__":
    unittest.main(verbosity=2)
