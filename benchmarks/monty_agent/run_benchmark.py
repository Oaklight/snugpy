#!/usr/bin/env python3
"""Minimal agent-sandbox benchmark: Monty vs CPython 3.14 (SnugPy and system).

Run from a Python 3.14 environment that has pydantic-monty installed:

    python run_benchmark.py --snugpy-python /path/to/snugpy/bin/python3 \
        --output results/local.json

Optional: --skip-density, --skip-limits, --quick.

Security tiers measured here (see README.md for the full tier model):
  T0 unsafe in-process exec (performance floor; NOT a sandbox)
  T1 language sandbox + crash-isolated worker (Monty default)
  T1b bare CPython subprocess (process boundary only; full host authority)
  T2 CPython subprocess + bubblewrap (kernel namespaces, empty env, isolated
      host network, read-only /usr and runtime, private tmpfs). This is a
      partial capability match: host /usr is readable and execve/FFI remain.
  T3 container/VM/remote -- discussed in the report, not measured here.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import platform
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from workloads import (  # noqa: E402
    AGENT_BLOCKS,
    AGENT_EXPECT,
    COMPUTE_WORKLOADS,
    IMPORT_MATRIX,
    SECURITY_PROBES,
    TOOL_ADD,
    TOOL_ECHO,
    TRIVIAL,
    TRIVIAL_EXPECT,
)

BWRAP = shutil.which("bwrap")


def now() -> float:
    return time.perf_counter()


def ms(seconds: float) -> float:
    return round(seconds * 1000, 4)


def median(values: list[float]) -> float:
    return statistics.median(values) if values else float("nan")


def pct(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def summarize(samples: list[float]) -> dict:
    return {
        "n": len(samples),
        "median_ms": ms(median(samples)),
        "p95_ms": ms(pct(samples, 0.95)),
        "min_ms": ms(min(samples)),
        "max_ms": ms(max(samples)),
    }


def run_cmd(
    argv: list[str],
    *,
    env: dict | None = None,
    timeout: float = 60,
    input_text: str | None = None,
) -> subprocess.CompletedProcess:
    return subprocess.run(
        argv, capture_output=True, text=True, env=env, timeout=timeout, input=input_text
    )


def bwrap_argv(python: str, code: str, *, extra_bind: str | None = None) -> list[str]:
    argv = [
        BWRAP,
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--cap-drop",
        "ALL",
        "--clearenv",
        "--ro-bind",
        "/usr",
        "/usr",
        "--ro-bind",
        "/lib",
        "/lib",
        "--symlink",
        "usr/bin",
        "/bin",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--tmpfs",
        "/tmp",
        "--setenv",
        "PATH",
        "/usr/bin:/bin",
        "--setenv",
        "LC_ALL",
        "C.UTF-8",
    ]
    # Optional multilib directories are common on x86-64 but absent elsewhere.
    for lib in ("/lib64", "/lib32"):
        argv += ["--ro-bind-try", lib, lib]
    python_path = Path(shutil.which(python) or python).resolve()
    runtime_prefix = python_path.parent.parent
    if runtime_prefix not in (Path("/"), Path("/usr")) and runtime_prefix.exists():
        argv += ["--ro-bind", str(runtime_prefix), str(runtime_prefix)]
    if extra_bind:
        argv += ["--ro-bind-try", extra_bind, extra_bind]
    # -s: no user site-packages. A deployed runtime is isolated from the
    # caller's ~/.local, and leaving it on adds unrelated editable installs.
    argv += [str(python_path), "-s", "-c", code]
    return argv


def bwrap_usable(snugpy_python: str) -> bool:
    """Return True only when bwrap can actually create the T2 sandbox."""
    if not BWRAP:
        return False
    try:
        cp = run_cmd(bwrap_argv(snugpy_python, TRIVIAL), timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return cp.returncode == 0 and cp.stdout.strip() == TRIVIAL_EXPECT


class CPythonWorker:
    """Drives cpython_worker.py over line-delimited JSON (no security claim)."""

    def __init__(self, python: str, *, sandbox: bool = False, env: dict | None = None):
        self.python = python
        self.sandbox = sandbox
        self.env = env
        self.proc: subprocess.Popen | None = None
        self.next_id = 0
        self.host_handlers: dict = {}

    def start(self) -> float:
        if self.sandbox:
            if not BWRAP:
                raise RuntimeError("bwrap not found")
            argv = bwrap_argv(self.python, "", extra_bind=str(HERE))
            # bwrap_argv ends with python -s -c ''; replace with worker invocation
            argv = argv[:-4] + [self.python, "-s", str(HERE / "cpython_worker.py")]
        else:
            argv = [self.python, "-s", str(HERE / "cpython_worker.py")]
        t = now()
        self.proc = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=self.env,
            bufsize=1,
        )
        ready = self._read()
        assert ready.get("event") == "ready", ready
        self.pid = ready["pid"]
        return now() - t

    def _read(self) -> dict:
        line = self.proc.stdout.readline()
        if not line:
            err = self.proc.stderr.read() if self.proc.stderr else ""
            raise RuntimeError(f"worker closed stdout; stderr={err[-2000:]}")
        return json.loads(line)

    def _request(self, payload: dict) -> dict:
        self.next_id += 1
        payload = {"id": self.next_id, **payload}
        self.proc.stdin.write(json.dumps(payload, separators=(",", ":")) + "\n")
        self.proc.stdin.flush()
        return self._read()

    def exec(self, code: str) -> dict:
        # Host calls from the worker arrive as events before the final done.
        self.next_id += 1
        req_id = self.next_id
        self.proc.stdin.write(
            json.dumps(
                {"id": req_id, "op": "exec", "code": code}, separators=(",", ":")
            )
            + "\n"
        )
        self.proc.stdin.flush()
        while True:
            event = self._read()
            if event.get("event") == "host_call":
                handler = self.host_handlers[event["name"]]
                try:
                    value = handler(*event["args"])
                    reply = {
                        "id": req_id,
                        "op": "host_result",
                        "call_id": event["call_id"],
                        "ok": True,
                        "value": value,
                    }
                except BaseException as exc:
                    reply = {
                        "id": req_id,
                        "op": "host_result",
                        "call_id": event["call_id"],
                        "ok": False,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                self.proc.stdin.write(json.dumps(reply, separators=(",", ":")) + "\n")
                self.proc.stdin.flush()
                continue
            assert event.get("event") == "done", event
            return event

    def set_inputs(self, values: dict) -> None:
        reply = self._request({"op": "set_inputs", "values": values})
        assert reply.get("ok"), reply

    def setup_host(self, names: list[str]) -> None:
        reply = self._request({"op": "setup_host", "names": names})
        assert reply.get("ok"), reply

    def close(self) -> None:
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.write(
                    json.dumps({"id": 999999, "op": "shutdown"}) + "\n"
                )
                self.proc.stdin.flush()
            except Exception:
                pass
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.close()


def proc_rss_kib(pid: int) -> int:
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1])
    except FileNotFoundError:
        pass
    return 0


def proc_status(pid: int) -> dict:
    wanted = (
        "Name",
        "Pid",
        "PPid",
        "Uid",
        "Gid",
        "VmRSS",
        "VmSize",
        "Threads",
        "CapEff",
        "CapPrm",
        "CapBnd",
        "NoNewPrivs",
        "Seccomp",
        "Seccomp_filters",
    )
    out = {}
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            key = line.split(":", 1)[0]
            if key in wanted:
                out[key] = line.split(":", 1)[1].strip()
        try:
            out["environ_bytes"] = len(Path(f"/proc/{pid}/environ").read_bytes())
        except PermissionError:
            out["environ_bytes"] = "permission-denied"
        try:
            out["cwd"] = os.readlink(f"/proc/{pid}/cwd")
        except (PermissionError, OSError):
            out["cwd"] = "permission-denied"
        out["cgroup"] = Path(f"/proc/{pid}/cgroup").read_text().strip()
        out["namespaces"] = {}
        for ns in ("pid", "mnt", "net", "user", "uts", "ipc", "cgroup"):
            try:
                out["namespaces"][ns] = os.readlink(f"/proc/{pid}/ns/{ns}")
            except (PermissionError, OSError):
                out["namespaces"][ns] = "permission-denied"
        out["limits"] = {}
        try:
            limit_lines = Path(f"/proc/{pid}/limits").read_text().splitlines()[1:]
        except PermissionError:
            limit_lines = []
        for line in limit_lines:
            parts = line.rsplit(None, 3)
            if len(parts) == 4 and parts[0] in (
                "Max cpu time",
                "Max address space",
                "Max processes",
                "Max open files",
            ):
                out["limits"][parts[0]] = {"soft": parts[1], "hard": parts[2]}
    except FileNotFoundError:
        pass
    return out


def descendants(root_pid: int) -> list[int]:
    """All descendants of root_pid (host PIDs), for inspecting bwrap children."""
    parents: dict[int, int] = {}
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            stat = Path(f"/proc/{entry}/stat").read_text()
            parents[int(entry)] = int(stat.rsplit(")", 1)[1].split()[1])
        except (FileNotFoundError, ValueError, IndexError):
            continue
    found: list[int] = []
    frontier = [root_pid]
    while frontier:
        current = frontier.pop()
        for pid, ppid in parents.items():
            if ppid == current and pid not in found:
                found.append(pid)
                frontier.append(pid)
    return found


def find_monty_workers(root_pid: int | None = None) -> list[int]:
    """Find Monty workers descended from root_pid, not unrelated host processes."""
    root = os.getpid() if root_pid is None else root_pid
    pids = []
    for pid in descendants(root):
        try:
            argv = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        except (FileNotFoundError, PermissionError):
            continue
        if len(argv) > 1 and argv[0].endswith(b"monty") and argv[1] == b"subprocess":
            pids.append(pid)
    return pids


class MontyAdapter:
    def __init__(self, monty_python: str):
        self.monty_python = monty_python
        # Import in this process: run_benchmark itself runs under monty_python.
        from pydantic_monty import Monty

        self.Monty = Monty

    def version(self) -> str:
        from pydantic_monty import __version__

        return __version__


# --------------------------------------------------------------------------
# B. Startup / new sandbox
# --------------------------------------------------------------------------
def bench_startup(
    snugpy_py: str,
    system_py: str,
    monty: MontyAdapter,
    rounds: int,
    bwrap_wrapper: str | None = None,
) -> dict:
    from pydantic_monty import CollectString

    result: dict = {"rounds": rounds}

    # Monty: pool creation (spawn worker) + first checkout/feed.
    samples = []
    for _ in range(rounds):
        t = now()
        collector = CollectString()
        with monty.Monty() as pool:
            with pool.checkout() as session:
                session.feed_run(TRIVIAL, print_callback=collector)
        assert collector.output.strip() == TRIVIAL_EXPECT, collector.output
        samples.append(now() - t)
    result["monty_new_pool"] = summarize(samples)

    # Monty: warm pool, checkout + feed after idle (published methodology).
    with monty.Monty() as pool:
        with pool.checkout() as session:
            session.feed_run(TRIVIAL)
        samples = []
        for _ in range(rounds):
            time.sleep(0.05)
            collector = CollectString()
            t = now()
            with pool.checkout() as session:
                session.feed_run(TRIVIAL, print_callback=collector)
            samples.append(now() - t)
        assert collector.output.strip() == TRIVIAL_EXPECT
        result["monty_warm_checkout"] = summarize(samples)

    # Fresh worker per checkout: the setting Monty recommends for callers
    # that do not trust each other. This includes process spawn per task.
    samples = []
    with monty.Monty(max_checkouts_per_worker=1) as pool:
        for _ in range(rounds):
            collector = CollectString()
            t = now()
            with pool.checkout() as session:
                session.feed_run(TRIVIAL, print_callback=collector)
            samples.append(now() - t)
            assert collector.output.strip() == TRIVIAL_EXPECT
    result["monty_fresh_worker_per_checkout"] = summarize(samples)

    if bwrap_wrapper:
        samples = []
        for _ in range(rounds):
            collector = CollectString()
            t = now()
            with monty.Monty(binary_path=bwrap_wrapper) as pool:
                with pool.checkout() as session:
                    session.feed_run(TRIVIAL, print_callback=collector)
            samples.append(now() - t)
            assert collector.output.strip() == TRIVIAL_EXPECT
        result["monty_bwrap_worker_new_pool"] = summarize(samples)
        samples = []
        collector = CollectString()
        with monty.Monty(binary_path=bwrap_wrapper) as pool:
            with pool.checkout() as session:
                session.feed_run(TRIVIAL, print_callback=collector)
            for _ in range(rounds):
                time.sleep(0.05)
                collector = CollectString()
                t = now()
                with pool.checkout() as session:
                    session.feed_run(TRIVIAL, print_callback=collector)
                samples.append(now() - t)
        result["monty_bwrap_worker_warm_checkout"] = summarize(samples)

    for label, python in (("snugpy", snugpy_py), ("system", system_py)):
        samples = []
        for _ in range(rounds):
            t = now()
            cp = run_cmd([python, "-s", "-c", TRIVIAL])
            assert cp.stdout.strip() == TRIVIAL_EXPECT, (cp.stdout, cp.stderr)
            samples.append(now() - t)
        result[f"cpython_one_shot_{label}"] = summarize(samples)

        samples = []
        for _ in range(rounds):
            t = now()
            worker = CPythonWorker(python)
            worker.start()
            reply = worker.exec(TRIVIAL)
            worker.close()
            assert reply["stdout"].strip() == TRIVIAL_EXPECT, reply
            samples.append(now() - t)
        result[f"cpython_worker_spawn_{label}"] = summarize(samples)

    if BWRAP:
        samples = []
        for _ in range(rounds):
            t = now()
            cp = run_cmd(bwrap_argv(snugpy_py, TRIVIAL))
            assert cp.stdout.strip() == TRIVIAL_EXPECT, (cp.stdout, cp.stderr)
            samples.append(now() - t)
        result["cpython_one_shot_bwrap_snugpy"] = summarize(samples)

        samples = []
        for _ in range(rounds):
            t = now()
            worker = CPythonWorker(snugpy_py, sandbox=True)
            worker.start()
            reply = worker.exec(TRIVIAL)
            worker.close()
            assert reply["stdout"].strip() == TRIVIAL_EXPECT, reply
            samples.append(now() - t)
        result["cpython_worker_spawn_bwrap_snugpy"] = summarize(samples)

    # T0 unsafe in-process exec, performance floor only.
    import contextlib
    import io

    namespace = {"__name__": "__main__"}
    samples = []
    sink = io.StringIO()
    for _ in range(max(rounds * 10, 200)):
        t = now()
        with contextlib.redirect_stdout(sink):
            exec(compile(TRIVIAL, "<bench>", "exec"), namespace)
        samples.append(now() - t)
    result["cpython_inprocess_exec_unsafe"] = summarize(samples)
    return result


# --------------------------------------------------------------------------
# C. Agent session: ten stateful REPL turns
# --------------------------------------------------------------------------
def replay(i: int) -> str:
    return "\n".join(AGENT_BLOCKS[:i])


def bench_agent(
    snugpy_py: str, system_py: str, monty: MontyAdapter, rounds: int
) -> dict:
    from pydantic_monty import CollectString

    result: dict = {"rounds": rounds}

    def monty_run() -> str:
        collector = CollectString()
        with monty.Monty() as pool:
            with pool.checkout() as session:
                for block in AGENT_BLOCKS:
                    session.feed_run(block, print_callback=collector)
        return collector.output.strip()

    assert monty_run() == AGENT_EXPECT
    samples = []
    for _ in range(rounds):
        t = now()
        out = monty_run()
        samples.append(now() - t)
        assert out == AGENT_EXPECT
    result["monty_pool_new_per_session"] = summarize(samples)

    # Warm pool: same session semantics, one checkout.
    with monty.Monty() as pool:

        def warm_run() -> str:
            collector = CollectString()
            with pool.checkout() as session:
                for block in AGENT_BLOCKS:
                    session.feed_run(block, print_callback=collector)
            return collector.output.strip()

        assert warm_run() == AGENT_EXPECT
        samples = []
        for _ in range(rounds):
            t = now()
            out = warm_run()
            samples.append(now() - t)
            assert out == AGENT_EXPECT
        result["monty_warm_session"] = summarize(samples)

    for label, python in (("snugpy", snugpy_py), ("system", system_py)):
        samples = []
        for _ in range(rounds):
            t = now()
            with CPythonWorker(python) as worker:
                out = ""
                for block in AGENT_BLOCKS:
                    reply = worker.exec(block)
                    assert reply["ok"], reply
                    out += reply["stdout"]
            assert out.strip() == AGENT_EXPECT, out
            samples.append(now() - t)
        result[f"cpython_worker_spawn_plus_session_{label}"] = summarize(samples)

        # Warm persistent worker: excludes process startup.
        with CPythonWorker(python) as worker:
            samples = []
            for _ in range(rounds):
                t = now()
                out = ""
                for block in AGENT_BLOCKS:
                    reply = worker.exec(block)
                    assert reply["ok"], reply
                    out += reply["stdout"]
                samples.append(now() - t)
                assert out.strip() == AGENT_EXPECT, out
        result[f"cpython_worker_warm_session_{label}"] = summarize(samples)

        # Replayed one-shot: command n re-runs blocks 1..n.
        samples = []
        for _ in range(max(3, rounds // 3)):
            t = now()
            out = ""
            for i in range(1, len(AGENT_BLOCKS) + 1):
                cp = run_cmd([python, "-s", "-c", replay(i)])
                assert cp.returncode == 0, cp.stderr
                out = cp.stdout
            assert out.strip() == AGENT_EXPECT, out
            samples.append(now() - t)
        result[f"cpython_one_shot_replay_{label}"] = summarize(samples)

    if BWRAP:
        samples = []
        for _ in range(max(3, rounds // 3)):
            t = now()
            out = ""
            for i in range(1, len(AGENT_BLOCKS) + 1):
                cp = run_cmd(bwrap_argv(snugpy_py, replay(i)))
                assert cp.returncode == 0, cp.stderr
                out = cp.stdout
            assert out.strip() == AGENT_EXPECT
            samples.append(now() - t)
        result["cpython_bwrap_replay_snugpy"] = summarize(samples)

        samples = []
        for _ in range(rounds):
            t = now()
            with CPythonWorker(snugpy_py, sandbox=True) as worker:
                out = ""
                for block in AGENT_BLOCKS:
                    reply = worker.exec(block)
                    assert reply["ok"], reply
                    out += reply["stdout"]
            assert out.strip() == AGENT_EXPECT, out
            samples.append(now() - t)
        result["cpython_worker_bwrap_session_snugpy"] = summarize(samples)

        samples = []
        with CPythonWorker(snugpy_py, sandbox=True) as worker:
            for _ in range(rounds):
                t = now()
                out = ""
                for block in AGENT_BLOCKS:
                    reply = worker.exec(block)
                    assert reply["ok"], reply
                    out += reply["stdout"]
                samples.append(now() - t)
                assert out.strip() == AGENT_EXPECT, out
        result["cpython_worker_bwrap_warm_session_snugpy"] = summarize(samples)

    samples = []
    for _ in range(max(rounds * 5, 100)):
        namespace = {"__name__": "__main__"}
        sink = io.StringIO()
        t = now()
        with contextlib.redirect_stdout(sink):
            for block in AGENT_BLOCKS:
                exec(compile(block, "<bench>", "exec"), namespace)
        samples.append(now() - t)
        assert sink.getvalue().strip() == AGENT_EXPECT
    result["cpython_inprocess_exec_unsafe"] = summarize(samples)
    return result


# --------------------------------------------------------------------------
# D. Compute workloads (execution only, warm interpreter)
# --------------------------------------------------------------------------
def bench_compute(
    snugpy_py: str, system_py: str, monty: MontyAdapter, rounds: int
) -> dict:
    from pydantic_monty import CollectString

    result: dict = {"rounds": rounds, "workloads": {}}

    with monty.Monty() as pool:
        with pool.checkout() as session:
            for name, (code, _) in COMPUTE_WORKLOADS.items():
                collector = CollectString()
                session.feed_run(code, print_callback=collector)  # warm compile/caches
                samples = []
                for _ in range(rounds):
                    collector = CollectString()
                    t = now()
                    session.feed_run(code, print_callback=collector)
                    samples.append(now() - t)
                result["workloads"].setdefault(name, {})["monty"] = summarize(samples)
                result["workloads"][name]["output_monty"] = collector.output.strip()

    for label, python in (("snugpy", snugpy_py), ("system", system_py)):
        with CPythonWorker(python) as worker:
            for name, (code, _) in COMPUTE_WORKLOADS.items():
                reply = worker.exec(code)
                assert reply["ok"], (name, reply)
                expected = reply["stdout"]
                samples = []
                for _ in range(rounds):
                    t = now()
                    reply = worker.exec(code)
                    samples.append(now() - t)
                    assert reply["ok"], (name, reply)
                result["workloads"].setdefault(name, {})[f"cpython_worker_{label}"] = (
                    summarize(samples)
                )
                result["workloads"][name][f"output_{label}"] = expected.strip()

    # Cross-check outputs (Monty vs both CPython builds) once.
    for name, (_code, expected) in COMPUTE_WORKLOADS.items():
        outputs = {
            key: result["workloads"][name].get(f"output_{key}")
            for key in ("monty", "snugpy", "system")
        }
        assert all(value is not None for value in outputs.values()), (name, outputs)
        assert len(set(outputs.values())) == 1, (name, outputs)
        if expected is not None:
            assert outputs["monty"] == expected, (name, outputs["monty"], expected)
        result["workloads"][name]["output_match"] = True
    return result


# --------------------------------------------------------------------------
# E. Host-call serialization / RPC
# --------------------------------------------------------------------------
def bench_tool_calls(
    snugpy_py: str, system_py: str, monty: MontyAdapter, rounds: int
) -> dict:
    from pydantic_monty import CollectString

    result: dict = {"rounds": rounds, "calls": {}}
    for n in (100, 1000):
        code = TOOL_ADD.format(n=n)
        samples = []
        with monty.Monty() as pool:
            with pool.checkout(limits={"max_suspensions": 100_000}) as session:
                for _ in range(rounds):
                    collector = CollectString()
                    t = now()
                    session.feed_run(
                        code,
                        external_lookup={"host_add": lambda a, b: a + b},
                        print_callback=collector,
                    )
                    samples.append(now() - t)
                    assert collector.output.strip() == str(n * (n - 1) // 2 + n), (
                        collector.output
                    )
        result["calls"][f"n={n}"] = {"monty": summarize(samples)}
        samples = []
        with CPythonWorker(snugpy_py) as worker:
            worker.setup_host(["host_add"])
            worker.host_handlers["host_add"] = lambda a, b: a + b
            for _ in range(rounds):
                t = now()
                reply = worker.exec(code)
                samples.append(now() - t)
                assert reply["ok"], reply
                assert reply["stdout"].strip() == str(n * (n - 1) // 2 + n), reply
        result["calls"][f"n={n}"]["cpython_worker_snugpy"] = summarize(samples)
        # Unsafe in-process floor.
        namespace = {"__name__": "__main__", "host_add": lambda a, b: a + b}
        samples = []
        sink = io.StringIO()
        for _ in range(rounds):
            t = now()
            with contextlib.redirect_stdout(sink):
                exec(compile(code, "<bench>", "exec"), namespace)
            samples.append(now() - t)
        result["calls"][f"n={n}"]["cpython_inprocess_unsafe"] = summarize(samples)

    result["payload_echo"] = {}
    for size in (0, 1024, 100 * 1024, 1024 * 1024):
        payload = "x" * size
        code = TOOL_ECHO
        samples = []
        with monty.Monty() as pool:
            with pool.checkout(limits={"max_suspensions": 1_000}) as session:
                for _ in range(max(3, rounds // 2)):
                    collector = CollectString()
                    t = now()
                    session.feed_run(
                        code,
                        inputs={"data": payload},
                        external_lookup={"host_echo": lambda x: x},
                        print_callback=collector,
                    )
                    samples.append(now() - t)
                    assert collector.output.split(" ")[0] == str(size), collector.output
        result["payload_echo"][f"bytes={size}"] = {"monty": summarize(samples)}

        samples = []
        with CPythonWorker(snugpy_py) as worker:
            worker.set_inputs({"data": payload})
            worker.setup_host(["host_echo"])
            worker.host_handlers["host_echo"] = lambda x: x
            for _ in range(max(3, rounds // 2)):
                t = now()
                reply = worker.exec(code)
                samples.append(now() - t)
                assert reply["ok"], reply
                assert reply["stdout"].split(" ")[0] == str(size), reply
        result["payload_echo"][f"bytes={size}"]["cpython_worker_snugpy"] = summarize(
            samples
        )
    return result


# --------------------------------------------------------------------------
# F. Resource-limit enforcement
# --------------------------------------------------------------------------
def bench_limits(
    snugpy_py: str, monty: MontyAdapter, *, allow_unbounded: bool = False
) -> dict:
    import resource

    result: dict = {}

    def monty_case(
        name: str,
        code: str,
        limits: dict | None,
        external=None,
        pool_kwargs: dict | None = None,
    ):
        t = now()
        try:
            with monty.Monty(**(pool_kwargs or {})) as pool:
                with pool.checkout(limits=limits) as session:
                    session.feed_run(code, external_lookup=external)
            outcome = {"ok": True}
        except BaseException as exc:
            outcome = {
                "ok": False,
                "error": type(exc).__name__,
                "message": str(exc).splitlines()[0][:240],
            }
        outcome["elapsed_ms"] = ms(now() - t)
        result[name] = outcome

    monty_case(
        "monty_memory_soft_10MB", "x = [0] * 100_000_000", {"max_memory": 10_000_000}
    )
    monty_case(
        "monty_string_prealloc_10MB", "x = 'a' * 10**9", {"max_memory": 10_000_000}
    )
    if allow_unbounded:
        # This intentionally removes the VM memory budget. Run it only inside
        # an external cgroup/ulimit that can contain a multi-GB allocation.
        monty_case("monty_no_memory_limit_1TB", "x = 'a' * 10**12", None)
    else:
        result["monty_no_memory_limit_1TB"] = {
            "skipped": True,
            "reason": (
                "unbounded allocation; pass --allow-unbounded-allocation "
                "only inside an external memory cgroup"
            ),
        }
    monty_case(
        "monty_no_vm_limit_pool_request_timeout",
        "x = 1\nwhile True:\n    x += 1",
        None,
        pool_kwargs={"request_timeout": 0.2},
    )
    monty_case(
        "monty_feed_time_200ms",
        "x = 1\nwhile True:\n    x += 1",
        {"max_feed_duration_secs": 0.2},
    )
    monty_case(
        "monty_turn_time_100ms",
        "x = 1\nwhile True:\n    x += 1",
        {"max_feed_duration_secs": 0.2, "max_turn_duration_secs": 0.1},
    )
    monty_case(
        "monty_recursion_100",
        "def f():\n    return f()\nf()",
        {"max_recursion_depth": 100},
    )
    monty_case(
        "monty_suspensions_5",
        "total = 0\nfor i in range(100):\n    total += host_add(i, 1)\ntotal",
        {"max_suspensions": 5},
        external={"host_add": lambda a, b: a + b},
    )
    monty_case(
        "monty_sleep_budget",
        "import time\ntime.sleep(5)",
        {"max_total_sleep_secs": 0.1},
    )
    monty_case(
        "monty_sleep_not_charged_to_feed",
        "import time\ntime.sleep(0.3)",
        {"max_feed_duration_secs": 0.1},
    )
    result["monty_sleep_not_charged_to_feed"]["message"] = (
        "returned normally; system sleep is outside the feed budget"
    )

    # CPython RLIMIT_AS / RLIMIT_CPU in a fresh subprocess. preexec_fn is
    # POSIX-only and is intentionally explicit: this is the caller's job.
    def cpython_rlimit(name: str, code: str, limits: dict):
        def preexec():
            for key, value in limits.items():
                resource.setrlimit(key, (value, value))

        t = now()
        try:
            cp = subprocess.run(
                [snugpy_py, "-s", "-c", code],
                capture_output=True,
                text=True,
                timeout=20,
                preexec_fn=preexec,
            )
            outcome = {
                "ok": cp.returncode == 0,
                "returncode": cp.returncode,
                "stdout": cp.stdout.strip()[:120],
                "stderr_tail": cp.stderr.strip().splitlines()[-1][:240]
                if cp.stderr.strip()
                else "",
            }
        except subprocess.TimeoutExpired:
            outcome = {"ok": False, "error": "parent_timeout"}
        outcome["elapsed_ms"] = ms(now() - t)
        result[name] = outcome

    cpython_rlimit(
        "cpython_RLIMIT_AS_64MB",
        "x = [0] * 100_000_000",
        {resource.RLIMIT_AS: 64 * 1024 * 1024},
    )
    cpython_rlimit(
        "cpython_RLIMIT_CPU_1s",
        "x = 1\nwhile True:\n    x += 1",
        {resource.RLIMIT_CPU: 1},
    )
    with tempfile.TemporaryDirectory(prefix="snugpy-rlimit-") as tmp:
        bigfile = Path(tmp) / "bigfile"
        cpython_rlimit(
            "cpython_RLIMIT_FSIZE_1MB",
            f"open({str(bigfile)!r}, 'wb').write(b'x' * 4_000_000)",
            {resource.RLIMIT_FSIZE: 1_000_000},
        )
    return result


# --------------------------------------------------------------------------
# G. Capability matrix
# --------------------------------------------------------------------------
def bench_security(snugpy_py: str, monty: MontyAdapter) -> dict:
    result: dict = {"probes": {}, "worker_status": {}}
    with tempfile.TemporaryDirectory(prefix="snugpy-probes-") as tmp:
        host_file = Path(tmp) / "host_secret"
        host_file.write_text("HOST-SECRET-DO-NOT-LEAK")
        probe_id = f"{os.getpid()}-{time.time_ns()}"
        write_paths = {
            tier: Path(f"/tmp/snugpy-probe-{probe_id}-{tier}")
            for tier in (
                "monty",
                "cpython_subprocess",
                "cpython_bwrap",
                "cpython_inprocess_unsafe",
            )
        }
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", 0))
        listener.listen(8)
        port = listener.getsockname()[1]

        def render(template: str, tier: str) -> str:
            return template.format(
                host_file=repr(str(host_file)),
                write_file=repr(str(write_paths[tier])),
                port=port,
            )

        try:
            for name, template in SECURITY_PROBES.items():
                entry: dict = {}
                # Monty: no host capabilities are configured.
                code = render(template, "monty")
                try:
                    with monty.Monty() as pool:
                        with pool.checkout() as session:
                            session.feed_run(code)
                    entry["monty"] = {
                        "ok": True,
                        "host_write_exists": write_paths["monty"].exists(),
                    }
                except BaseException as exc:
                    entry["monty"] = {
                        "ok": False,
                        "error": type(exc).__name__,
                        "message": str(exc).splitlines()[0][:160],
                        "host_write_exists": write_paths["monty"].exists(),
                    }
                # Bare CPython subprocess: process boundary only, same authority.
                code = render(template, "cpython_subprocess")
                cp = run_cmd([snugpy_py, "-s", "-c", code], timeout=15)
                entry["cpython_subprocess"] = {
                    "ok": cp.returncode == 0,
                    "output": cp.stdout.strip()[:120],
                    "error": cp.stderr.strip().splitlines()[-1][:160]
                    if cp.stderr.strip()
                    else "",
                    "host_write_exists": write_paths["cpython_subprocess"].exists(),
                }
                # Kernel-namespace tier: host /usr is readable, host /tmp is not.
                if BWRAP:
                    code = render(template, "cpython_bwrap")
                    cp = run_cmd(bwrap_argv(snugpy_py, code), timeout=15)
                    entry["cpython_bwrap"] = {
                        "ok": cp.returncode == 0,
                        "output": cp.stdout.strip()[:120],
                        "error": cp.stderr.strip().splitlines()[-1][:160]
                        if cp.stderr.strip()
                        else "",
                        "host_write_exists": write_paths["cpython_bwrap"].exists(),
                    }
                # T0 unsafe in-process floor.
                code = render(template, "cpython_inprocess_unsafe")
                buf = io.StringIO()
                try:
                    with contextlib.redirect_stdout(buf):
                        exec(compile(code, "<probe>", "exec"), {"__name__": "__main__"})
                    entry["cpython_inprocess_unsafe"] = {
                        "ok": True,
                        "output": buf.getvalue().strip()[:120],
                        "host_write_exists": write_paths[
                            "cpython_inprocess_unsafe"
                        ].exists(),
                    }
                except BaseException as exc:
                    entry["cpython_inprocess_unsafe"] = {
                        "ok": False,
                        "error": type(exc).__name__,
                        "message": str(exc).splitlines()[0][:160],
                        "host_write_exists": write_paths[
                            "cpython_inprocess_unsafe"
                        ].exists(),
                    }
                for path in write_paths.values():
                    path.unlink(missing_ok=True)
                result["probes"][name] = entry
        finally:
            listener.close()

        # Inspect the OS-level boundary of one worker per tier.
        with monty.Monty() as pool:
            with pool.checkout() as session:
                session.feed_run(TRIVIAL)
                for pid in find_monty_workers():
                    result["worker_status"][f"monty_worker_{pid}"] = proc_status(pid)
        with CPythonWorker(snugpy_py) as worker:
            result["worker_status"][f"cpython_worker_{worker.pid}"] = proc_status(
                worker.pid
            )
        if BWRAP:
            with CPythonWorker(snugpy_py, sandbox=True) as worker:
                result["worker_status"]["bwrap_worker_inner_pid"] = worker.pid
                for child in descendants(worker.proc.pid):
                    result["worker_status"][f"bwrap_worker_host_{child}"] = proc_status(
                        child
                    )
            probe = (
                "import json, os, sys, time\n"
                "print(json.dumps({'pid': os.getpid()}))\n"
                "time.sleep(5)\n"
            )
            proc = subprocess.Popen(
                bwrap_argv(snugpy_py, probe),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                line = proc.stdout.readline()
                json.loads(line)  # wait for the sandboxed process to start
                # Find the bwrap child by walking /proc for our child tree.
                time.sleep(0.2)
                children = []
                for entry in os.listdir("/proc"):
                    if not entry.isdigit():
                        continue
                    try:
                        stat = Path(f"/proc/{entry}/stat").read_text()
                        if int(stat.rsplit(")", 1)[1].split()[1]) == os.getpid():
                            children.append(int(entry))
                    except (FileNotFoundError, ValueError, IndexError):
                        continue
                result["worker_status"]["bwrap_launcher_children"] = children
                result["worker_status"][f"bwrap_launcher_{proc.pid}"] = proc_status(
                    proc.pid
                )
                for child in descendants(proc.pid):
                    result["worker_status"][f"bwrap_descendant_{child}"] = proc_status(
                        child
                    )
            finally:
                proc.kill()
                proc.wait()
    return result


# --------------------------------------------------------------------------
# H. Concurrency / density
# --------------------------------------------------------------------------
def bench_density(snugpy_py: str, monty: MontyAdapter, counts: list[int]) -> dict:
    result: dict = {"counts": counts, "tiers": {}}
    for n in counts:
        tier: dict = {}
        # Monty: pre-warm n workers, then hold n sessions and run one feed each.
        t = now()
        with monty.Monty(min_processes=n, max_processes=n, pre_warm=n) as pool:
            spawn_s = now() - t
            t = now()
            with contextlib.ExitStack() as stack:
                sessions = [stack.enter_context(pool.checkout()) for _ in range(n)]
                for session in sessions:
                    assert session.feed_run("1 + 1") == 2
                run_s = now() - t
                pids = find_monty_workers()
                assert len(pids) == n, (n, pids)
                rss_total = sum(proc_rss_kib(pid) for pid in pids)
                tier["monty"] = {
                    "spawn_total_ms": ms(spawn_s),
                    "run_total_ms": ms(run_s),
                    "workers_seen": len(pids),
                    "rss_total_kib": rss_total,
                    "rss_per_worker_kib": round(rss_total / n),
                }
        # CPython persistent workers (SnugPy runtime).
        workers = []
        t = now()
        for _ in range(n):
            worker = CPythonWorker(snugpy_py)
            worker.start()
            workers.append(worker)
        spawn_s = now() - t
        t = now()
        for worker in workers:
            reply = worker.exec(TRIVIAL)
            assert reply["stdout"].strip() == TRIVIAL_EXPECT
        run_s = now() - t
        rss_total = sum(proc_rss_kib(w.pid) for w in workers)
        tier["cpython_worker_snugpy"] = {
            "spawn_total_ms": ms(spawn_s),
            "run_total_ms": ms(run_s),
            "workers_seen": len(workers),
            "rss_total_kib": rss_total,
            "rss_per_worker_kib": round(rss_total / n),
        }
        for worker in workers:
            worker.close()
        result["tiers"][f"n={n}"] = tier
    return result


# --------------------------------------------------------------------------
# I. Imports
# --------------------------------------------------------------------------
def bench_imports(snugpy_py: str, monty: MontyAdapter) -> dict:
    from pydantic_monty import CollectString

    result: dict = {"modules": {}}
    # Use a fresh Monty session and a fresh CPython process per module so
    # import order and failed imports cannot contaminate later probes.
    with monty.Monty() as pool:
        for module in IMPORT_MATRIX:
            code = f"import {module}\nprint('ok')"
            try:
                collector = CollectString()
                with pool.checkout() as session:
                    session.feed_run(code, print_callback=collector)
                result["modules"][module] = {"monty": True}
            except BaseException as exc:
                result["modules"][module] = {
                    "monty": False,
                    "monty_error": type(exc).__name__,
                }
    for module in IMPORT_MATRIX:
        with CPythonWorker(snugpy_py) as worker:
            reply = worker.exec(f"import {module}\nprint('ok')")
        entry = result["modules"][module]
        entry["cpython_snugpy"] = bool(reply["ok"])
        if not reply["ok"]:
            entry["cpython_error"] = reply.get("error")
    return result


# --------------------------------------------------------------------------
# I2. Import startup cost (fresh interpreter)
# --------------------------------------------------------------------------
def bench_import_startup(snugpy_py: str, monty: MontyAdapter, rounds: int) -> dict:
    modules = [
        "json",
        "ssl",
        "sqlite3",
        "ctypes",
        "asyncio",
        "traceback",
        "dataclasses",
        "enum",
        "numpy",
    ]
    result: dict = {"rounds": rounds, "modules": {}}
    for module in modules:
        code = f"import {module}"
        entry: dict = {}
        samples = []
        ok = True
        for _ in range(rounds):
            t = now()
            cp = run_cmd([snugpy_py, "-s", "-c", code], timeout=20)
            samples.append(now() - t)
            ok = ok and cp.returncode == 0
        entry["snugpy_one_shot"] = summarize(samples)
        entry["snugpy_ok"] = ok

        samples = []
        ok = True
        for _ in range(rounds):
            t = now()
            try:
                with monty.Monty() as pool:
                    with pool.checkout() as session:
                        session.feed_run(code)
            except BaseException:
                ok = False
            samples.append(now() - t)
        entry["monty_new_pool"] = summarize(samples)
        entry["monty_ok"] = ok
        result["modules"][module] = entry
    return result


# --------------------------------------------------------------------------
# J. Session snapshots
# --------------------------------------------------------------------------
def bench_snapshot(monty: MontyAdapter) -> dict:
    result: dict = {}
    with monty.Monty() as pool:
        with pool.checkout() as session:
            session.feed_run("x = 40\ndef add(a, b):\n    return a + b")
            t = now()
            state = session.dump()
            result["dump_ms"] = ms(now() - t)
            result["dump_bytes"] = len(state) if state is not None else None
        t = now()
        with pool.checkout() as session:
            session.load_session(state)
            out = session.feed_run("add(x, 2)")
        result["restore_plus_feed_ms"] = ms(now() - t)
        result["restored_output"] = str(out).strip() if out is not None else None
        assert out == 42, out
    return result


# --------------------------------------------------------------------------
# Environment / size inventory
# --------------------------------------------------------------------------
def dir_size(path: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += (Path(root) / name).lstat().st_size
            except FileNotFoundError:
                pass
    return total


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def environment(
    snugpy_py: str, system_py: str, monty: MontyAdapter, archives: list[Path]
) -> dict:
    repo_root = HERE.parent.parent
    info: dict = {
        "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_model": next(
            (
                line.split(":", 1)[1].strip()
                for line in Path("/proc/cpuinfo").read_text().splitlines()
                if line.startswith("model name")
            ),
            "unknown",
        ),
        "logical_cpus": os.cpu_count(),
        "loadavg": os.getloadavg(),
        "glibc": run_cmd(["ldd", "--version"]).stdout.splitlines()[0],
        "python_runner": sys.version,
        "monty_version": monty.version(),
        "snugpy_python": snugpy_py,
        "snugpy_version": run_cmd(
            [snugpy_py, "-s", "-c", "import sys; print(sys.version)"]
        ).stdout.strip(),
        "snugpy_config_args": run_cmd(
            [
                snugpy_py,
                "-s",
                "-c",
                "import sysconfig; print(sysconfig.get_config_var('CONFIG_ARGS'))",
            ]
        ).stdout.strip(),
        "system_python": system_py,
        "system_config_args": run_cmd(
            [
                system_py,
                "-s",
                "-c",
                "import sysconfig; print(sysconfig.get_config_var('CONFIG_ARGS'))",
            ]
        ).stdout.strip(),
        "bwrap": BWRAP,
        "bwrap_version": run_cmd([BWRAP, "--version"]).stdout.strip()
        if BWRAP
        else None,
        "harness_sha256": {
            name: sha256_file(HERE / name)
            for name in (
                "run_benchmark.py",
                "workloads.py",
                "cpython_worker.py",
                "monty_bwrap_wrapper.sh",
            )
        },
    }
    snugpy_prefix = Path(snugpy_py).resolve().parent.parent
    info["snugpy_installed_bytes"] = dir_size(snugpy_prefix)
    if not archives:
        archives = sorted((repo_root / "dist").glob("*.tar.xz"))
    info["snugpy_archive_candidates"] = [str(path) for path in archives]
    info["snugpy_archive_sha256"] = {path.name: sha256_file(path) for path in archives}
    import pydantic_monty

    pkg = Path(pydantic_monty.__file__).resolve().parent
    info["monty_python_package_bytes"] = dir_size(pkg)
    binary = Path(sys.executable).parent / "monty"
    if not binary.exists():
        found = shutil.which("monty")
        binary = Path(found) if found else None
    info["monty_worker_binary"] = str(binary) if binary else None
    info["monty_worker_binary_bytes"] = binary.stat().st_size if binary else None
    info["monty_worker_binary_sha256"] = sha256_file(binary) if binary else None
    info["monty_runtime_dist_info_bytes"] = dir_size(
        pkg.parent / f"pydantic_monty_runtime-{monty.version()}.dist-info"
    )
    return info


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--snugpy-python", required=True)
    parser.add_argument(
        "--snugpy-archive",
        action="append",
        default=[],
        help="SnugPy runtime archive to hash; repeatable",
    )
    parser.add_argument("--system-python", default=sys.executable)
    parser.add_argument("--output", required=True)
    parser.add_argument("--rounds", type=int, default=15)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--skip-density", action="store_true")
    parser.add_argument("--skip-limits", action="store_true")
    parser.add_argument(
        "--allow-unbounded-allocation",
        action="store_true",
        help=(
            "include the 1 TB no-limit probe; only use this "
            "inside an external memory cgroup"
        ),
    )
    parser.add_argument("--density-counts", default="1,4,16")
    parser.add_argument(
        "--monty-bwrap-wrapper",
        default=None,
        help="optional wrapper that execs the monty worker under bwrap",
    )
    args = parser.parse_args()

    for archive in args.snugpy_archive:
        if not Path(archive).is_file():
            parser.error(f"SnugPy archive not found: {archive}")

    global BWRAP
    if BWRAP and not bwrap_usable(args.snugpy_python):
        print(
            "warning: bwrap is installed but the T2 probe failed; skipping T2 tiers",
            file=sys.stderr,
        )
        BWRAP = None
    if not BWRAP:
        args.monty_bwrap_wrapper = None

    rounds = 5 if args.quick else args.rounds
    if args.monty_bwrap_wrapper:
        # Monty spawns workers with an empty environment, so the wrapper must
        # resolve the binary relative to its own location. Install it next to
        # the worker binary in this benchmark's venv.
        source = Path(args.monty_bwrap_wrapper)
        if not source.is_file():
            parser.error(f"bwrap wrapper not found: {source}")
        target = Path(sys.executable).parent / "monty-bwrap"
        if target.exists() and target.read_bytes() != source.read_bytes():
            backup = target.with_name(f"{target.name}.bak-{os.getpid()}")
            shutil.copy2(target, backup)
            print(f"backed up existing {target} to {backup}", file=sys.stderr)
        shutil.copyfile(source, target)
        target.chmod(0o755)
        args.monty_bwrap_wrapper = str(target)
    monty = MontyAdapter(sys.executable)
    report: dict = {
        "config": vars(args),
        "environment": environment(
            args.snugpy_python,
            args.system_python,
            monty,
            [Path(path) for path in args.snugpy_archive],
        ),
    }
    print("environment collected", flush=True)
    report["startup"] = bench_startup(
        args.snugpy_python, args.system_python, monty, rounds, args.monty_bwrap_wrapper
    )
    print("startup done", flush=True)
    report["agent_session"] = bench_agent(
        args.snugpy_python, args.system_python, monty, rounds
    )
    print("agent done", flush=True)
    report["compute"] = bench_compute(
        args.snugpy_python, args.system_python, monty, max(3, rounds // 2)
    )
    print("compute done", flush=True)
    report["tool_calls"] = bench_tool_calls(
        args.snugpy_python, args.system_python, monty, max(3, rounds // 2)
    )
    print("tool calls done", flush=True)
    if not args.skip_limits:
        report["limits"] = bench_limits(
            args.snugpy_python, monty, allow_unbounded=args.allow_unbounded_allocation
        )
        print("limits done", flush=True)
    report["security"] = bench_security(args.snugpy_python, monty)
    print("security done", flush=True)
    if not args.skip_density:
        counts = [int(x) for x in args.density_counts.split(",") if x]
        report["density"] = bench_density(args.snugpy_python, monty, counts)
        print("density done", flush=True)
    report["imports"] = bench_imports(args.snugpy_python, monty)
    print("imports done", flush=True)
    report["import_startup"] = bench_import_startup(
        args.snugpy_python, monty, max(3, rounds // 3)
    )
    print("import startup done", flush=True)
    report["snapshot"] = bench_snapshot(monty)
    print("snapshot done", flush=True)

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
