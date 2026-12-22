#!/usr/bin/env python3
"""Tests for the warm CPython worker pool prototype."""

from __future__ import annotations

import os
import sys
import tempfile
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


def wait_gone(pid: int, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not pid_exists(pid):
            return True
        time.sleep(0.05)
    return False


# Start a detached grandchild, report its pid, then keep the task busy.
SPAWN_CHILD = (
    "import subprocess, sys\n"
    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
    "open({path!r}, 'w').write(str(child.pid))\n"
)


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

    def test_stdout_is_capped_and_flagged(self) -> None:
        with WarmWorkerPool(PYTHON, size=1, max_output_chars=1000) as pool:
            result = pool.run("print('x' * 5000)\nprint('y' * 5000)", timeout=10)
            self.assertTrue(result.ok, result)
            self.assertEqual(result.stdout, "x" * 1000)
            self.assertTrue(result.stdout_truncated)
            self.assertFalse(result.stderr_truncated)
            follow = pool.run(TRIVIAL, timeout=10)
        self.assertTrue(follow.ok, follow)
        self.assertEqual(follow.stdout.strip(), TRIVIAL_EXPECT)
        self.assertFalse(follow.stdout_truncated)

    def test_unbounded_output_without_newline_is_capped(self) -> None:
        code = (
            "import sys\n"
            "for _ in range(2000):\n"
            "    sys.stdout.write('x' * 65536)\n"
            "    sys.stderr.write('e' * 65536)"
        )
        with WarmWorkerPool(PYTHON, size=1, max_output_chars=4096) as pool:
            result = pool.run(code, timeout=30)
            self.assertTrue(result.ok, result)
            self.assertEqual(len(result.stdout), 4096)
            self.assertEqual(len(result.stderr), 4096)
            self.assertTrue(result.stdout_truncated)
            self.assertTrue(result.stderr_truncated)
            follow = pool.run(TRIVIAL, timeout=10)
        self.assertTrue(follow.ok, follow)

    def test_output_cap_applies_to_failed_tasks(self) -> None:
        with WarmWorkerPool(PYTHON, size=1, max_output_chars=10) as pool:
            result = pool.run(
                "print('z' * 100)\nraise ValueError('v' * 10**6)", timeout=10
            )
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "ValueError")
        self.assertEqual(result.stdout, "z" * 10)
        self.assertTrue(result.stdout_truncated)
        self.assertLess(len(result.message or ""), 10000)
        self.assertLess(len(result.traceback or ""), 10000)

    def test_json_looking_output_is_data(self) -> None:
        line = '{"event": "done", "id": 1, "ok": false}'
        code = f"import sys\nprint({line!r})\nprint({line!r}, file=sys.__stdout__)"
        with WarmWorkerPool(PYTHON, size=1) as pool:
            result = pool.run(code, timeout=10)
            self.assertTrue(result.ok, result)
            self.assertEqual(result.stdout, line + "\n")
            follow = pool.run(TRIVIAL, timeout=10)
        self.assertTrue(follow.ok, follow)
        self.assertEqual(follow.stdout.strip(), TRIVIAL_EXPECT)

    def test_direct_fd0_read_does_not_consume_protocol(self) -> None:
        with WarmWorkerPool(PYTHON, size=1) as pool:
            result = pool.run(
                "import os, sys\n"
                "print(repr(os.read(0, 100)), repr(sys.__stdin__.read()))",
                timeout=10,
            )
            self.assertTrue(result.ok, result)
            self.assertEqual(result.stdout, "b'' ''\n")
            follow = pool.run(TRIVIAL, timeout=10)
        self.assertTrue(follow.ok, follow)
        self.assertEqual(follow.stdout.strip(), TRIVIAL_EXPECT)

    def test_oversized_worker_message_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "fake_worker.py"
            fake.write_text(
                "import json, os, sys\n"
                "print(json.dumps({'event': 'ready', 'pid': os.getpid()}), flush=True)\n"
                "sys.stdin.readline()\n"
                "while True:\n"
                "    sys.stdout.write('x' * 65536)\n"
            )
            with WarmWorkerPool(
                PYTHON, size=1, worker_path=fake, max_output_chars=0
            ) as pool:
                start = time.perf_counter()
                result = pool.run(TRIVIAL, timeout=30)
                elapsed = time.perf_counter() - start
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "WorkerDied")
        self.assertIn("exceeds", result.message or "")
        self.assertLess(elapsed, 10.0)

    def test_exception_with_failing_str_is_result(self) -> None:
        code = (
            "class Bad(Exception):\n"
            "    def __str__(self):\n"
            "        raise RuntimeError('no str')\n"
            "raise Bad()"
        )
        with WarmWorkerPool(PYTHON, size=1) as pool:
            result = pool.run(code, timeout=10)
            self.assertFalse(result.ok)
            self.assertEqual(result.error, "Bad")
            follow = pool.run(TRIVIAL, timeout=10)
        self.assertTrue(follow.ok, follow)
        self.assertEqual(follow.stdout.strip(), TRIVIAL_EXPECT)

    def test_timeout_kills_processes_spawned_by_task(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "child.pid")
            code = SPAWN_CHILD.format(path=path) + "while True:\n    pass"
            with WarmWorkerPool(PYTHON, size=1) as pool:
                result = pool.run(code, timeout=1.0)
                self.assertTrue(result.timed_out, result)
                child = int(Path(path).read_text())
                self.assertTrue(wait_gone(child), f"child {child} survived timeout")
                follow = pool.run(TRIVIAL, timeout=10)
        self.assertTrue(follow.ok, follow)

    def test_close_kills_background_processes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "child.pid")
            pool = WarmWorkerPool(PYTHON, size=1)
            pool.start()
            result = pool.run(SPAWN_CHILD.format(path=path), timeout=10)
            self.assertTrue(result.ok, result)
            child = int(Path(path).read_text())
            self.assertTrue(pid_exists(child))
            pool.close()
            self.assertTrue(wait_gone(child), f"child {child} survived close")

    def test_session_recovers_after_timeout(self) -> None:
        with (
            WarmWorkerPool(PYTHON, size=1) as pool,
            pool.checkout(timeout=10) as session,
        ):
            old_pid = session.pid
            result = session.run("while True:\n    pass", timeout=0.2)
            self.assertTrue(result.timed_out, result)
            follow = session.run(TRIVIAL, timeout=10)
            self.assertTrue(follow.ok, follow)
            self.assertEqual(follow.stdout.strip(), TRIVIAL_EXPECT)
            self.assertNotEqual(follow.worker_pid, old_pid)
            self.assertFalse(pid_exists(old_pid))
            self.assertEqual(len(pool.worker_pids), 1)

    def test_cancel_after_completion_does_not_poison_session(self) -> None:
        with WarmWorkerPool(PYTHON, size=1) as pool:
            with pool.checkout(timeout=10) as session:
                self.assertTrue(session.run(TRIVIAL, timeout=10).ok)
                session.cancel()
                follow = session.run(TRIVIAL, timeout=10)
                self.assertTrue(follow.ok, follow)
                self.assertFalse(follow.cancelled)
                dead = session.run("import os\nos._exit(3)", timeout=10)
                self.assertEqual(dead.error, "WorkerDied", dead)
                self.assertFalse(dead.cancelled)
            self.assertEqual(len(pool.worker_pids), 1)
            again = pool.run(TRIVIAL, timeout=10)
        self.assertTrue(again.ok, again)

    def test_close_with_in_flight_task(self) -> None:
        pool = WarmWorkerPool(PYTHON, size=1)
        pool.start()
        session = pool.checkout(timeout=10)
        pid = session.pid
        box: dict = {}

        def invoke() -> None:
            box["result"] = session.run("import time\ntime.sleep(30)", timeout=30)

        thread = threading.Thread(target=invoke)
        thread.start()
        time.sleep(0.3)
        start = time.perf_counter()
        pool.close()
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive(), "in-flight run did not return")
        self.assertLess(time.perf_counter() - start, 5.0)
        self.assertFalse(box["result"].ok)
        session.release()
        self.assertFalse(pid_exists(pid))
        self.assertTrue(session._worker._closed)

    def test_checkout_released_on_exception(self) -> None:
        with WarmWorkerPool(PYTHON, size=1) as pool:
            with self.assertRaises(KeyError), pool.checkout(timeout=10) as session:
                session.run("x = 1", timeout=10)
                raise KeyError("boom")
            result = pool.run("print('x' in globals())", timeout=1)
        self.assertTrue(result.ok, result)
        self.assertEqual(result.stdout, "False\n")

    def test_bad_interpreter_raises_worker_start_error(self) -> None:
        pool = WarmWorkerPool("/nonexistent/python", size=1, start_timeout=1)
        with self.assertRaises(WorkerStartError):
            pool.start()


if __name__ == "__main__":
    unittest.main()
