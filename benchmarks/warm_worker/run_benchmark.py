#!/usr/bin/env python3
"""Cold/warm latency benchmark for the warm CPython worker pool.

Run with any Python 3.10+ driver; workers use ``--python``:

    python run_benchmark.py --python /path/to/snugpy/bin/python3 \
        --output results/local-snugpy.json --rounds 30

Use ``--quick`` for a short smoke run. The benchmark measures cold worker
spawn plus first task, warm repeated tasks, a ten-turn stateful session, a
fresh-process baseline, the unsafe in-process floor, and timeout recovery.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from pool import WarmWorkerPool
from workloads import (
    AGENT_BLOCKS,
    AGENT_EXPECT,
    REPEAT_EXPECT,
    REPEAT_TASK,
    TRIVIAL,
    TRIVIAL_EXPECT,
)


def now() -> float:
    return time.perf_counter()


def ms(seconds: float) -> float:
    return round(seconds * 1000, 4)


def summarize(samples: list[float]) -> dict:
    """Median/p95/min/max in milliseconds, matching the Monty harness."""
    ordered = sorted(samples)
    return {
        "n": len(samples),
        "median_ms": ms(statistics.median(samples)),
        "p95_ms": ms(ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]),
        "min_ms": ms(ordered[0]),
        "max_ms": ms(ordered[-1]),
    }


def bench_cold(python: str, rounds: int) -> dict:
    """New worker per iteration: spawn, first task, and their sum."""
    spawn_samples: list[float] = []
    first_samples: list[float] = []
    total_samples: list[float] = []
    for _ in range(rounds):
        pool = WarmWorkerPool(python, size=1)
        start = now()
        pool.start()
        spawn_samples.append(now() - start)
        start = now()
        result = pool.run(TRIVIAL, timeout=30)
        first_samples.append(now() - start)
        pool.close()
        assert result.ok and result.stdout.strip() == TRIVIAL_EXPECT, result
        total_samples.append(spawn_samples[-1] + first_samples[-1])
    return {
        "rounds": rounds,
        "spawn": summarize(spawn_samples),
        "first_task": summarize(first_samples),
        "spawn_plus_first_task": summarize(total_samples),
    }


def bench_warm(python: str, rounds: int) -> dict:
    """Repeated trivial tasks on one pre-started worker."""
    with WarmWorkerPool(python, size=1) as pool:
        warmup = pool.run(TRIVIAL, timeout=30)
        assert warmup.ok and warmup.stdout.strip() == TRIVIAL_EXPECT, warmup
        samples: list[float] = []
        pids: set[int] = set()
        for _ in range(rounds):
            start = now()
            result = pool.run(TRIVIAL, timeout=30)
            samples.append(now() - start)
            assert result.ok and result.stdout.strip() == TRIVIAL_EXPECT, result
            assert result.worker_pid is not None
            pids.add(result.worker_pid)
    return {
        "rounds": rounds,
        "task": summarize(samples),
        "worker_pids": sorted(pids),
        "warmup": warmup.to_dict(),
    }


def bench_repeated(python: str, count: int) -> dict:
    """Many distinct short tasks on one warm worker."""
    samples: list[float] = []
    pids: set[int] = set()
    with WarmWorkerPool(python, size=1) as pool:
        start_all = now()
        for index in range(count):
            code = REPEAT_TASK.format(n=index)
            expected = REPEAT_EXPECT.format(n=index, square=index * index)
            start = now()
            result = pool.run(code, timeout=30)
            samples.append(now() - start)
            assert result.ok and result.stdout.strip() == expected, (index, result)
            assert result.worker_pid is not None
            pids.add(result.worker_pid)
        total = now() - start_all
    return {
        "count": count,
        "total_ms": ms(total),
        "tasks_per_s": round(count / total, 2),
        "task": summarize(samples),
        "worker_pids": sorted(pids),
    }


def run_session(pool: WarmWorkerPool) -> str:
    output = ""
    with pool.checkout(timeout=30) as session:
        for block in AGENT_BLOCKS:
            result = session.run(block, timeout=30)
            assert result.ok, result
            output += result.stdout
    return output


def bench_agent_session(python: str, rounds: int) -> dict:
    """Ten stateful turns on a warm worker vs a fresh worker per session."""
    with WarmWorkerPool(python, size=1) as pool:
        assert run_session(pool).strip() == AGENT_EXPECT
        warm_samples: list[float] = []
        for _ in range(rounds):
            start = now()
            output = run_session(pool)
            warm_samples.append(now() - start)
            assert output.strip() == AGENT_EXPECT, output
    cold_samples: list[float] = []
    for _ in range(rounds):
        start = now()
        with WarmWorkerPool(python, size=1) as pool:
            output = run_session(pool)
        cold_samples.append(now() - start)
        assert output.strip() == AGENT_EXPECT, output
    return {
        "rounds": rounds,
        "turns": len(AGENT_BLOCKS),
        "warm_checkout_session": summarize(warm_samples),
        "cold_worker_session": summarize(cold_samples),
    }


def bench_one_shot(python: str, rounds: int) -> dict:
    """Fresh interpreter per task, the baseline a warm pool avoids."""
    samples: list[float] = []
    for _ in range(rounds):
        start = now()
        completed = subprocess.run(
            [python, "-s", "-c", TRIVIAL],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
        samples.append(now() - start)
        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.strip() == TRIVIAL_EXPECT, completed.stdout
    return {"rounds": rounds, "process_per_task": summarize(samples)}


def bench_inprocess_unsafe(rounds: int) -> dict:
    """Performance floor only. In-process exec is NOT a sandbox."""
    namespace = {"__name": "__main__"}
    sink = io.StringIO()
    samples: list[float] = []
    for _ in range(max(rounds * 10, 200)):
        sink.seek(0)
        sink.truncate(0)
        start = now()
        with contextlib.redirect_stdout(sink):
            # Unsafe floor: in-process exec is the point of this baseline.
            exec(compile(TRIVIAL, "<bench>", "exec"), namespace)  # noqa: S102
        samples.append(now() - start)
        assert sink.getvalue().strip() == TRIVIAL_EXPECT
    return {"rounds": len(samples), "exec": summarize(samples)}


def bench_timeout(python: str, rounds: int) -> dict:
    """Deadline detection, replacement spawn, and the next warm task."""
    detection: list[float] = []
    replacement: list[float] = []
    recovery: list[float] = []
    budget_s = 0.2
    with WarmWorkerPool(python, size=1) as pool:
        previous_pid = pool.worker_pids[0]
        for _ in range(rounds):
            session = pool.checkout(timeout=30)
            start = now()
            result = session.run("while True:\n    pass", timeout=budget_s)
            detection.append(now() - start)
            assert result.timed_out and result.error == "Timeout", result
            assert not result.ok
            assert session.pid == previous_pid
            start = now()
            session.release()
            replacement.append(now() - start)
            start = now()
            follow = pool.run(TRIVIAL, timeout=30)
            recovery.append(now() - start)
            assert follow.ok and follow.stdout.strip() == TRIVIAL_EXPECT, follow
            assert follow.worker_pid != previous_pid, (previous_pid, follow.worker_pid)
            previous_pid = follow.worker_pid
    return {
        "rounds": rounds,
        "budget_ms": budget_s * 1000,
        "detect": summarize(detection),
        "replacement_ready": summarize(replacement),
        "recovery_task": summarize(recovery),
    }


def environment(python: str) -> dict:
    version = subprocess.run(
        [python, "-s", "-c", "import sys; print(sys.version)"],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    info = {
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
        )
        if Path("/proc/cpuinfo").exists()
        else "unknown",
        "logical_cpus": os.cpu_count(),
        "loadavg": os.getloadavg(),
        "python": python,
        "python_version": version.stdout.strip(),
        "driver_version": sys.version,
        "worker_files": {
            name: hashlib.sha256((HERE / name).read_bytes()).hexdigest()[:16]
            for name in ("worker.py", "pool.py", "workloads.py")
        },
    }
    return info


def print_row(label: str, stats: dict) -> None:
    print(
        f"{label:34s} median={stats['median_ms']:9.3f} ms p95={stats['p95_ms']:9.3f} ms"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--python",
        default=sys.executable,
        help="interpreter for workers (default: the driver interpreter)",
    )
    parser.add_argument("--output", required=True, help="JSON result path")
    parser.add_argument("--rounds", type=int, default=30)
    parser.add_argument("--repeat", type=int, default=200)
    parser.add_argument("--quick", action="store_true", help="5 rounds, 20 repeats")
    args = parser.parse_args()

    rounds = 5 if args.quick else args.rounds
    repeat = 20 if args.quick else args.repeat

    report: dict = {
        "config": vars(args),
        "environment": environment(args.python),
    }
    print("environment collected", flush=True)
    report["cold"] = bench_cold(args.python, rounds)
    print("cold done", flush=True)
    report["warm"] = bench_warm(args.python, rounds)
    print("warm done", flush=True)
    report["repeated"] = bench_repeated(args.python, repeat)
    print("repeated done", flush=True)
    report["agent_session"] = bench_agent_session(args.python, rounds)
    print("agent session done", flush=True)
    report["one_shot"] = bench_one_shot(args.python, rounds)
    print("one-shot baseline done", flush=True)
    report["inprocess_unsafe"] = bench_inprocess_unsafe(rounds)
    print("in-process floor done", flush=True)
    report["timeout"] = bench_timeout(args.python, max(3, rounds // 3))
    print("timeout done", flush=True)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(f"wrote {output}")
    print_row("cold spawn", report["cold"]["spawn"])
    print_row("cold first task", report["cold"]["first_task"])
    print_row("cold spawn + first task", report["cold"]["spawn_plus_first_task"])
    print_row("warm task", report["warm"]["task"])
    print_row("warm 10-turn session", report["agent_session"]["warm_checkout_session"])
    print_row("cold 10-turn session", report["agent_session"]["cold_worker_session"])
    print_row("one-shot process", report["one_shot"]["process_per_task"])
    print_row("in-process exec (unsafe)", report["inprocess_unsafe"]["exec"])
    print_row("timeout detection", report["timeout"]["detect"])
    print_row("replacement ready", report["timeout"]["replacement_ready"])
    print_row("task after timeout", report["timeout"]["recovery_task"])


if __name__ == "__main__":
    main()
