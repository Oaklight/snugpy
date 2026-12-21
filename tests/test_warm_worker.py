#!/usr/bin/env python3
"""Tests for the warm CPython worker pool prototype."""

from __future__ import annotations

import os
import sys
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from benchmarks.warm_worker.pool import WarmWorkerPool, WorkerStartError
from benchmarks.warm_worker.workloads import TRIVIAL, TRIVIAL_EXPECT

PYTHON = sys.executable


def pid_exists(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


@unittest.skipIf(os.name == "nt", "prototype uses POSIX select on pipes")
class WarmWorkerPoolTests(unittest.TestCase):
    def test_stdout_and_stderr_capture(self) -> None:
        with WarmWorkerPool(PYTHON, size=1) as pool:
            result = pool.run(
                "import sys\nprint('out')\nprint('err', file=sys.stderr)",
                timeout=10,
            )
        self.assertTrue(result.ok, result)
        self.assertEqual(result.stdout, "out\n")
        self.assertEqual(result.stderr, "err\n")

    def test_state_persists_within_checkout(self) -> None:
        with (
            WarmWorkerPool(PYTHON, size=1) as pool,
            pool.checkout(timeout=10) as session,
        ):
            first = session.run("x = 40", timeout=10)
            second = session.run("print(x + 2)", timeout=10)
        self.assertTrue(first.ok, first)
        self.assertTrue(second.ok, second)
        self.assertEqual(second.stdout, "42\n")

    def test_pool_run_resets_globals_between_tasks(self) -> None:
        with WarmWorkerPool(PYTHON, size=1) as pool:
            self.assertTrue(pool.run("x = 40", timeout=10).ok)
            result = pool.run("print('x' in globals())", timeout=10)
        self.assertTrue(result.ok, result)
        self.assertEqual(result.stdout, "False\n")

    def test_exception_is_result_and_worker_survives(self) -> None:
        with WarmWorkerPool(PYTHON, size=1) as pool:
            result = pool.run("1 / 0", timeout=10)
            self.assertFalse(result.ok)
            self.assertEqual(result.error, "ZeroDivisionError")
            self.assertIn("division by zero", result.message or "")
            self.assertIn("Traceback", result.traceback or "")
            follow = pool.run(TRIVIAL, timeout=10)
        self.assertTrue(follow.ok, follow)
        self.assertEqual(follow.stdout.strip(), TRIVIAL_EXPECT)

    def test_syntax_error_is_result(self) -> None:
        with WarmWorkerPool(PYTHON, size=1) as pool:
            result = pool.run("def broken(:", timeout=10)
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "SyntaxError")

    def test_input_gets_eof_instead_of_protocol(self) -> None:
        with WarmWorkerPool(PYTHON, size=1) as pool:
            result = pool.run("input('prompt> ')", timeout=10)
            self.assertFalse(result.ok)
            self.assertEqual(result.error, "EOFError")
            follow = pool.run(TRIVIAL, timeout=10)
        self.assertTrue(follow.ok, follow)
        self.assertEqual(follow.stdout.strip(), TRIVIAL_EXPECT)

    def test_large_stdout_does_not_desync_protocol(self) -> None:
        with WarmWorkerPool(PYTHON, size=1) as pool:
            result = pool.run("print('x' * 100000)", timeout=10)
            self.assertTrue(result.ok, result)
            self.assertEqual(len(result.stdout), 100001)
            follow = pool.run(TRIVIAL, timeout=10)
        self.assertTrue(follow.ok, follow)
        self.assertEqual(follow.stdout.strip(), TRIVIAL_EXPECT)

    def test_direct_fd_writes_do_not_corrupt_protocol(self) -> None:
        code = (
            "import os\n"
            "os.write(1, b'stdout-noise\\n')\n"
            "os.write(2, b'stderr-noise\\n')\n"
            "print('captured')"
        )
        with WarmWorkerPool(PYTHON, size=1) as pool:
            result = pool.run(code, timeout=10)
            self.assertTrue(result.ok, result)
            self.assertEqual(result.stdout, "captured\n")
            follow = pool.run(TRIVIAL, timeout=10)
        self.assertTrue(follow.ok, follow)
        self.assertEqual(follow.stdout.strip(), TRIVIAL_EXPECT)

    def test_timeout_kills_worker_and_pool_recovers(self) -> None:
        with WarmWorkerPool(PYTHON, size=1) as pool:
            old_pid = pool.worker_pids[0]
            start = time.perf_counter()
            result = pool.run("while True:\n    pass", timeout=0.25)
            elapsed = time.perf_counter() - start
            self.assertFalse(result.ok)
            self.assertTrue(result.timed_out, result)
            self.assertEqual(result.error, "Timeout")
            self.assertEqual(result.worker_pid, old_pid)
            self.assertLess(elapsed, 5.0)
            follow = pool.run(TRIVIAL, timeout=10)
            self.assertTrue(follow.ok, follow)
            self.assertEqual(follow.stdout.strip(), TRIVIAL_EXPECT)
            self.assertNotEqual(follow.worker_pid, old_pid)

    def test_repeated_timeouts_leave_pool_usable(self) -> None:
        with WarmWorkerPool(PYTHON, size=1) as pool:
            for _ in range(3):
                result = pool.run("while True:\n    pass", timeout=0.1)
                self.assertTrue(result.timed_out, result)
            follow = pool.run(TRIVIAL, timeout=10)
        self.assertTrue(follow.ok, follow)
        self.assertEqual(follow.stdout.strip(), TRIVIAL_EXPECT)

    def test_cancel_from_another_thread(self) -> None:
        with WarmWorkerPool(PYTHON, size=1) as pool:
            with pool.checkout(timeout=10) as session:
                box: dict = {}

                def invoke() -> None:
                    box["result"] = session.run(
                        "import time\ntime.sleep(30)", timeout=30
                    )

                thread = threading.Thread(target=invoke)
                thread.start()
                time.sleep(0.3)
                session.cancel()
                thread.join(timeout=5)
                self.assertFalse(thread.is_alive(), "cancelled run did not return")
                result = box["result"]
                self.assertTrue(result.cancelled, result)
                self.assertEqual(result.error, "Cancelled")
            follow = pool.run(TRIVIAL, timeout=10)
        self.assertTrue(follow.ok, follow)
        self.assertEqual(follow.stdout.strip(), TRIVIAL_EXPECT)

    def test_repeated_tasks_reuse_one_worker(self) -> None:
        with WarmWorkerPool(PYTHON, size=1) as pool:
            pids = []
            for index in range(20):
                result = pool.run(f"print({index})", timeout=10)
                self.assertTrue(result.ok, result)
                self.assertEqual(result.stdout, f"{index}\n")
                pids.append(result.worker_pid)
        self.assertEqual(len(set(pids)), 1)

    def test_pool_size_limits_concurrent_checkouts(self) -> None:
        with WarmWorkerPool(PYTHON, size=2) as pool:
            first = pool.checkout(timeout=10)
            second = pool.checkout(timeout=10)
            with self.assertRaises(TimeoutError):
                pool.run(TRIVIAL, timeout=0.2)
            first.release()
            second.release()
            result = pool.run(TRIVIAL, timeout=10)
        self.assertTrue(result.ok, result)
        self.assertEqual(result.stdout.strip(), TRIVIAL_EXPECT)

    def test_close_stops_worker_process(self) -> None:
        pool = WarmWorkerPool(PYTHON, size=1)
        pool.start()
        pid = pool.worker_pids[0]
        self.assertTrue(pid_exists(pid))
        pool.close()
        pool.close()
        self.assertFalse(pid_exists(pid))

    def test_bad_interpreter_raises_worker_start_error(self) -> None:
        pool = WarmWorkerPool("/nonexistent/python", size=1, start_timeout=1)
        with self.assertRaises(WorkerStartError):
            pool.start()


if __name__ == "__main__":
    unittest.main()
