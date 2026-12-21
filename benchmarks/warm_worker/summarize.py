#!/usr/bin/env python3
"""Render a warm worker benchmark JSON file as Markdown.

Usage:
    python summarize.py results/local-snugpy.json > results/summary.md
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def row(label: str, stats: dict) -> str:
    return (
        f"| {label} | {stats['median_ms']:.3f} | {stats['p95_ms']:.3f} "
        f"| {stats['min_ms']:.3f} | {stats['max_ms']:.3f} |"
    )


def table(rows: list[tuple[str, dict]]) -> None:
    print("| Case | median ms | p95 ms | min ms | max ms |")
    print("|---|---:|---:|---:|---:|")
    for label, stats in rows:
        print(row(label, stats))
    print()


def main() -> None:
    data = json.loads(Path(sys.argv[1]).read_text())
    env = data["environment"]
    print(f"# Warm worker pool benchmark — {env['date_utc']}")
    print()
    print(
        f"- Host: {env['platform']}; {env['cpu_model']}; "
        f"{env['logical_cpus']} logical CPUs"
    )
    print(f"- Worker Python: `{env['python']}`")
    print(f"- Version: {env['python_version']}")
    print(f"- Load average: {', '.join(f'{value:.2f}' for value in env['loadavg'])}")
    print(
        "- Worker files: "
        + ", ".join(
            f"`{name}` {digest}" for name, digest in sorted(env["worker_files"].items())
        )
    )
    print()

    cold = data["cold"]
    warm = data["warm"]
    one_shot = data["one_shot"]["process_per_task"]
    inprocess = data["inprocess_unsafe"]["exec"]
    print("## Cold and warm task latency")
    print()
    table(
        [
            ("cold worker spawn", cold["spawn"]),
            ("cold first task", cold["first_task"]),
            ("cold spawn + first task", cold["spawn_plus_first_task"]),
            ("warm pool task", warm["task"]),
            ("one-shot `python -s -c`", one_shot),
            ("in-process `exec` (unsafe floor)", inprocess),
        ]
    )
    print(f"Warm worker PIDs observed: {warm['worker_pids']} ({warm['rounds']} tasks).")
    print()

    repeated = data["repeated"]
    print("## Repeated tasks")
    print()
    print(
        f"{repeated['count']} distinct tasks on one warm worker: "
        f"{repeated['total_ms']:.3f} ms total, "
        f"{repeated['tasks_per_s']:.1f} tasks/s, "
        f"median {repeated['task']['median_ms']:.3f} ms, "
        f"p95 {repeated['task']['p95_ms']:.3f} ms. "
        f"PIDs: {repeated['worker_pids']}."
    )
    print()

    session = data["agent_session"]
    print(f"## Stateful agent session ({session['turns']} turns)")
    print()
    table(
        [
            ("warm checkout session", session["warm_checkout_session"]),
            ("cold worker session", session["cold_worker_session"]),
        ]
    )

    timeout = data["timeout"]
    print("## Timeout and replacement")
    print()
    print(
        f"Budget: {timeout['budget_ms']:.0f} ms; "
        f"{timeout['rounds']} timeout/recovery cycles."
    )
    print()
    table(
        [
            ("timeout detection", timeout["detect"]),
            ("replacement ready", timeout["replacement_ready"]),
            ("first task on replacement", timeout["recovery_task"]),
        ]
    )


if __name__ == "__main__":
    main()
