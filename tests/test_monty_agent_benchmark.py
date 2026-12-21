#!/usr/bin/env python3
"""Unit tests for the Monty/SnugPy research benchmark harness."""

from __future__ import annotations

import contextlib
import io
import math
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH_DIR = ROOT / "benchmarks" / "monty_agent"
sys.path.insert(0, str(BENCH_DIR))

import run_benchmark  # noqa: E402
from workloads import (  # noqa: E402
    AGENT_BLOCKS,
    AGENT_EXPECT,
    COMPUTE_WORKLOADS,
    SECURITY_PROBES,
    TRIVIAL,
)


class BenchmarkHelperTests(unittest.TestCase):
    def test_summary_statistics(self) -> None:
        values = [float(value) for value in range(1, 101)]
        summary = run_benchmark.summarize(values)
        self.assertEqual(summary["n"], 100)
        self.assertEqual(summary["median_ms"], 50500.0)
        self.assertEqual(summary["min_ms"], 1000.0)
        self.assertEqual(summary["max_ms"], 100000.0)

    def test_percentile_empty(self) -> None:
        self.assertEqual(run_benchmark.pct([1.0, 2.0, 3.0], 0.95), 3.0)
        self.assertTrue(math.isnan(run_benchmark.pct([], 0.95)))

    def test_bwrap_argv_uses_optional_multilib_binds(self) -> None:
        original = run_benchmark.BWRAP
        self.addCleanup(setattr, run_benchmark, "BWRAP", original)
        run_benchmark.BWRAP = "/usr/bin/bwrap"
        argv = run_benchmark.bwrap_argv(sys.executable, TRIVIAL)
        self.assertIn("--ro-bind-try", argv)
        self.assertIn("/lib64", argv)
        self.assertNotIn(None, argv)
        self.assertEqual(
            argv[-4:], [str(Path(sys.executable).resolve()), "-s", "-c", TRIVIAL]
        )

    def test_security_probes_render_and_compile(self) -> None:
        for template in SECURITY_PROBES.values():
            code = template.format(
                host_file=repr("/tmp/host-secret"),
                write_file=repr("/tmp/write-marker"),
                port=12345,
            )
            compile(code, "<probe>", "exec")

    def test_probes_avoid_external_network_and_host_identity(self) -> None:
        self.assertNotIn("1.1.1.1", SECURITY_PROBES["network_connect"])
        self.assertIn("127.0.0.1", SECURITY_PROBES["network_connect"])
        self.assertNotIn("/etc/hostname", SECURITY_PROBES["read_host_file"])


class WorkloadTests(unittest.TestCase):
    def test_agent_session_matches_expected_output(self) -> None:
        namespace = {"__name__": "__main__"}
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            for block in AGENT_BLOCKS:
                exec(compile(block, "<agent>", "exec"), namespace)
        self.assertEqual(stdout.getvalue().strip(), AGENT_EXPECT)

    def test_compute_workloads_are_valid_and_deterministic(self) -> None:
        for name, (code, expected) in COMPUTE_WORKLOADS.items():
            with self.subTest(workload=name):
                outputs = []
                for _ in range(2):
                    cp = subprocess.run(
                        [sys.executable, "-s", "-c", code],
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    self.assertEqual(cp.returncode, 0, cp.stderr)
                    outputs.append(cp.stdout.strip())
                self.assertEqual(outputs[0], outputs[1])
                if expected is not None:
                    self.assertEqual(outputs[0], expected)


if __name__ == "__main__":
    unittest.main()
