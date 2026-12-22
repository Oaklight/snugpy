#!/usr/bin/env python3
"""Run one short synthetic coding-agent task.

The task reads a JSON fixture, materializes a small repository, applies
search/replace edits, compiles the changed Python files, checks the result,
and writes a report. It uses only the standard library.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path


def run_task(task_path: Path) -> dict[str, object]:
    task = json.loads(task_path.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="snugpy-agent-task-") as directory:
        root = Path(directory)
        copies = int(task.get("copies_per_file", 1))
        files = {}
        for index in range(copies):
            for relative, content in task["files"].items():
                target = relative if index == 0 else f"copy{index}/{relative}"
                files[target] = content
        for relative, content in files.items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

        jit = getattr(sys, "_jit", None)
        jit_enabled = bool(jit is not None and jit.is_enabled())
        jit_active = False
        jit_checks = 0
        changed = []
        rounds = int(task.get("work_rounds", 1))
        for round_number in range(rounds):
            for edit in task["edits"]:
                for prefix in [""] + [f"copy{index}" for index in range(1, copies)]:
                    relative = (
                        edit["path"] if not prefix else f"{prefix}/{edit['path']}"
                    )
                    path = root / relative
                    text = path.read_text(encoding="utf-8")
                    old = edit["old"] if round_number % 2 == 0 else edit["new"]
                    new = edit["new"] if round_number % 2 == 0 else edit["old"]
                    if old not in text:
                        raise RuntimeError(f"missing pattern in {relative}")
                    path.write_text(text.replace(old, new), encoding="utf-8")
                    changed.append(relative)
                    if jit_enabled:
                        jit_checks += 1
                        if jit_checks % 16 == 0 and jit.is_active():
                            jit_active = True
            if jit_enabled and jit.is_active():
                jit_active = True

        for relative in files:
            if relative.endswith(".py"):
                source = (root / relative).read_text(encoding="utf-8")
                compile(source, relative, "exec")

        report = []
        for relative in files:
            text = (root / relative).read_text(encoding="utf-8")
            if task["required_text"] not in text:
                raise RuntimeError(f"required text missing in {relative}")
            report.append(
                {
                    "path": relative,
                    "sha256": hashlib.sha256(text.encode()).hexdigest(),
                }
            )
        payload = json.dumps(report, sort_keys=True).encode()
        return {
            "task": task["task"],
            "files": len(report),
            "edits": len(changed),
            "digest": hashlib.sha256(payload).hexdigest(),
            "jit_active_observed": jit_active,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--task",
        type=Path,
        default=Path(__file__).with_name("agent_task.json"),
    )
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()
    if args.repeat < 1:
        raise SystemExit("repeat must be positive")

    durations = []
    activations = []
    result = {}
    for _ in range(args.repeat):
        started = time.perf_counter()
        result = run_task(args.task)
        durations.append(time.perf_counter() - started)
        activations.append(bool(result.get("jit_active_observed")))
    result["jit_active_observed"] = any(activations)
    print(
        json.dumps(
            {
                "python": sys.version.split()[0],
                "executable": sys.executable,
                "repeat": args.repeat,
                "seconds": durations,
                "jit_active_by_repeat": activations,
                "result": result,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
