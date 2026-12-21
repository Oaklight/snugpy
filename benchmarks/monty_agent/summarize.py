#!/usr/bin/env python3
"""Render the key benchmark tables from a run_benchmark.py JSON file."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def table(rows: list[tuple[str, dict]]) -> list[str]:
    lines = [
        "| Tier / workload | median ms | p95 ms | min ms | max ms |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, value in rows:
        if isinstance(value, dict) and "median_ms" in value:
            lines.append(
                f"| {name} | {value['median_ms']:.3f} | {value['p95_ms']:.3f} "
                f"| {value['min_ms']:.3f} | {value['max_ms']:.3f} |"
            )
    return lines


def density_key(name: str) -> int:
    return int(name.rsplit("=", 1)[1])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("json_file")
    args = parser.parse_args()
    r = json.loads(Path(args.json_file).read_text())
    env = r["environment"]
    out: list[str] = []
    out.append(f"# Benchmark summary — {env['date_utc']}")
    out.append("")
    out.append(
        f"- Host: {env['platform']}; {env['cpu_model']}; "
        f"{env['logical_cpus']} logical CPUs"
    )
    out.append(f"- SnugPy: {env['snugpy_version']}")
    out.append(
        f"- Monty: {env['monty_version']}; bwrap: {env.get('bwrap_version') or 'unavailable'}"
    )
    out.append(
        "- Generated from the local raw JSON, which is gitignored because it "
        "contains host paths and process metadata."
    )
    out.append("")
    for section, title in (
        ("startup", "Startup / new sandbox"),
        ("agent_session", "Agent session (10 stateful turns)"),
    ):
        out.append(f"## {title}")
        out.append("")
        out.extend(table(list(r[section].items())))
        out.append("")
    out.append("## Compute (warm interpreter)")
    out.append("")
    out.append("| Workload | Monty ms | SnugPy CPython ms | system CPython ms |")
    out.append("|---|---:|---:|---:|")
    for name, values in r["compute"]["workloads"].items():
        out.append(
            f"| {name} | {values['monty']['median_ms']:.3f} "
            f"| {values['cpython_worker_snugpy']['median_ms']:.3f} "
            f"| {values['cpython_worker_system']['median_ms']:.3f} |"
        )
    out.append("")
    out.append("## Host calls / serialization")
    out.append("")
    out.append("| Case | Monty ms | CPython worker ms | in-process ms |")
    out.append("|---|---:|---:|---:|")
    for name, values in r["tool_calls"]["calls"].items():
        out.append(
            f"| {name} | {values['monty']['median_ms']:.3f} "
            f"| {values['cpython_worker_snugpy']['median_ms']:.3f} "
            f"| {values['cpython_inprocess_unsafe']['median_ms']:.3f} |"
        )
    for name, values in r["tool_calls"]["payload_echo"].items():
        out.append(
            f"| echo {name} | {values['monty']['median_ms']:.3f} "
            f"| {values['cpython_worker_snugpy']['median_ms']:.3f} | — |"
        )
    out.append("")
    if "density" in r:
        out.append("## Density")
        out.append("")
        out.append(
            "| N workers | Monty spawn ms | Monty run ms | Monty KiB/worker | CPython spawn ms | CPython run ms | CPython KiB/worker |"
        )
        out.append("|---|---:|---:|---:|---:|---:|---:|")
        tiers = sorted(
            r["density"]["tiers"].items(), key=lambda item: density_key(item[0])
        )
        for name, values in tiers:
            m, c = values["monty"], values["cpython_worker_snugpy"]
            out.append(
                f"| {name} | {m['spawn_total_ms']:.3f} | {m['run_total_ms']:.3f} "
                f"| {m['rss_per_worker_kib']} | {c['spawn_total_ms']:.3f} "
                f"| {c['run_total_ms']:.3f} | {c['rss_per_worker_kib']} |"
            )
        out.append("")
    if "imports" in r:
        out.append("## Import matrix (fresh session/process per module)")
        out.append("")
        out.append("| Module | Monty | SnugPy CPython |")
        out.append("|---|---|---|")
        for name, values in r["imports"]["modules"].items():
            out.append(
                f"| {name} | {values.get('monty')} | {values.get('cpython_snugpy')} |"
            )
        out.append("")
    if "import_startup" in r:
        out.append("## Import startup (fresh interpreter / new pool)")
        out.append("")
        out.append(
            "| Module | SnugPy one-shot ms | SnugPy import ok | Monty new pool ms | Monty import ok |"
        )
        out.append("|---|---:|---|---:|---|")
        for name, values in r["import_startup"]["modules"].items():
            out.append(
                f"| {name} | {values['snugpy_one_shot']['median_ms']:.3f} "
                f"| {values['snugpy_ok']} | {values['monty_new_pool']['median_ms']:.3f} "
                f"| {values['monty_ok']} |"
            )
        out.append("")
    if "snapshot" in r:
        out.append("## Monty session snapshot")
        out.append("")
        out.append("| Metric | Value |")
        out.append("|---|---:|")
        for key, value in r["snapshot"].items():
            out.append(f"| {key} | {value} |")
        out.append("")
    if "limits" in r:
        out.append("## Limit enforcement")
        out.append("")
        out.append("| Case | elapsed ms | outcome |")
        out.append("|---|---:|---|")
        for name, value in r["limits"].items():
            if value.get("skipped"):
                outcome = f"skipped: {value.get('reason', '')}"
                elapsed = "—"
            else:
                outcome = (
                    value.get("message")
                    or value.get("error")
                    or f"rc={value.get('returncode')}"
                )
                elapsed = f"{value['elapsed_ms']:.3f}"
            out.append(f"| {name} | {elapsed} | {outcome[:120]} |")
        out.append("")
    out.append("## Capability probes")
    out.append("")
    out.append(
        "T2 is a partial match: host `/usr` is readable, and process creation/FFI remain allowed."
    )
    out.append("")
    out.append(
        "| Probe | Monty | CPython subprocess | CPython bwrap | CPython in-process (unsafe) |"
    )
    out.append("|---|---|---|---|---|")
    for name, values in r["security"]["probes"].items():
        cells = []
        for tier in (
            "monty",
            "cpython_subprocess",
            "cpython_bwrap",
            "cpython_inprocess_unsafe",
        ):
            value = values.get(tier)
            if value is None:
                cells.append("—")
            elif value["ok"]:
                cells.append(f"ALLOW `{value.get('output', '')[:24]}`")
            else:
                error = value.get("error", "").split(":", 1)[0]
                cells.append(f"deny ({error})")
        out.append(f"| {name} | " + " | ".join(cells) + " |")
    out.append("")
    print("\n".join(out))


if __name__ == "__main__":
    main()
