#!/usr/bin/env python3
"""Render a Markdown report from jit_bench.py and build metadata."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None


def _bytes(value: Any) -> str:
    number = _number(value)
    return "n/a" if number is None else f"{int(number):,}"


def _ms(value: Any) -> str:
    number = _number(value)
    return "n/a" if number is None else f"{number:.3f}"


def _pct(new: Any, old: Any) -> str:
    new_number = _number(new)
    old_number = _number(old)
    if new_number is None or old_number in (None, 0):
        return "n/a"
    return f"{(new_number - old_number) / old_number * 100.0:+.2f}%"


def _median(mapping: dict[str, Any], key: str) -> Any:
    value = mapping.get(key, {})
    return value.get("median_ms") if isinstance(value, dict) else None


def _mode(target: dict[str, Any], name: str) -> dict[str, Any]:
    modes = target.get("modes", {})
    return modes.get(name) or modes.get("default") or {}


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--build-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    parser.add_argument(
        "--existing-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    parser.add_argument("--torch-root", type=Path, default=Path("/tmp"))
    args = parser.parse_args()

    data = _read_json(args.benchmark)
    targets = data.get("targets", {})
    lines = [
        "# CPython 3.14.9 JIT benchmark",
        "",
        f"Generated: {data.get('created_at', 'n/a')}",
        "",
        (
            f"Host: `{data.get('host', 'n/a')}`. Build base commit: "
            f"`{data.get('commit', 'n/a')}`."
        ),
        "",
        (
            "JIT profiles use GCC for CPython and LLVM 19 for stencil generation. "
            "`jit` has the baseline optimization flags; `jit-size` adds `-Os`. "
            "The `PYTHON_JIT=0` runs are same-binary controls."
        ),
        "",
        (
            f"Samples per timing: {data.get('parameters', {}).get('runs', 'n/a')} "
            f"cold runs; {data.get('parameters', {}).get('agent_warm_repeats', 'n/a')} "
            "warm tasks per process; "
            f"{data.get('parameters', {}).get('pure_runs', 'n/a')} pure-Python runs."
        ),
        "",
        "## Toolchain and JIT activation",
        "",
        "| Target | Mode | JIT available | JIT enabled | Probe active | First active iteration |",
        "| --- | --- | --- | --- | --- | ---: |",
    ]
    for label, target in targets.items():
        for mode_name, mode in target.get("modes", {}).items():
            info = mode.get("python_info", {})
            probe = mode.get("pure_python", {}).get("jit_probe", {})
            lines.append(
                "| {label} | {mode} | {available} | {enabled} | {active} | {iteration} |".format(
                    label=label,
                    mode=mode_name,
                    available=info.get("jit_available"),
                    enabled=info.get("jit_enabled"),
                    active=mode.get("pure_python", {}).get("jit_active_any"),
                    iteration=probe.get("first_active_iteration"),
                )
            )

    lines.extend(
        [
            "",
            "## Sizes",
            "",
            (
                "`core` is the launcher plus the loaded libpython. "
                "`prefix` is the full unstripped install. Headless and nano "
                "installed sizes are stripped variant trees; archives are xz-compressed."
            ),
            "",
            "| Target | Core unstripped | Core stripped | Prefix | Headless installed | Headless archive | Nano installed | Nano archive |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for label, target in targets.items():
        sizes = target.get("sizes", {})
        variants = sizes.get("variants", {})
        headless = variants.get("headless", {})
        nano = variants.get("nano", {})
        lines.append(
            "| {label} | {core} | {stripped} | {prefix} | {hi} | {ha} | {ni} | {na} |".format(
                label=label,
                core=_bytes(sizes.get("core_unstripped_bytes")),
                stripped=_bytes(sizes.get("core_stripped_bytes")),
                prefix=_bytes(sizes.get("installed_total_bytes")),
                hi=_bytes(headless.get("installed_bytes")),
                ha=_bytes(headless.get("archive_bytes")),
                ni=_bytes(nano.get("installed_bytes")),
                na=_bytes(nano.get("archive_bytes")),
            )
        )

    lines.extend(
        [
            "",
            "## Latency and RSS",
            "",
            (
                "Times are medians in milliseconds. Cold agent wall time includes "
                "process startup; cold task time is measured inside the process. "
                "Warm task time is one task inside a process that runs repeated tasks."
            ),
            "",
            "| Target | Mode | Startup | Cold agent wall | Cold agent task | Warm agent task | Pure Python wall | CPU-bound | Startup RSS KiB | Agent RSS KiB |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for label, target in targets.items():
        for mode_name, mode in target.get("modes", {}).items():
            lines.append(
                "| {label} | {mode} | {startup} | {cold_wall} | {cold_task} | "
                "{warm} | {pure} | {cpu} | {rss_startup} | {rss_agent} |".format(
                    label=label,
                    mode=mode_name,
                    startup=_ms(_median(mode.get("startup", {}), "startup")),
                    cold_wall=_ms(_median(mode.get("agent_cold", {}), "process_wall")),
                    cold_task=_ms(_median(mode.get("agent_cold", {}), "task")),
                    warm=_ms(_median(mode.get("agent_warm", {}), "task")),
                    pure=_ms(_median(mode.get("pure_python", {}), "process_wall")),
                    cpu=_ms(_median(mode.get("cpu_bound", {}), "process_wall")),
                    rss_startup=mode.get("rss_kib", {}).get("startup_kib"),
                    rss_agent=mode.get("rss_kib", {}).get("agent_cold_kib"),
                )
            )

    lines.extend(
        [
            "",
            "## Pure-Python kernels",
            "",
            (
                "Median kernel time in milliseconds. Negative JIT delta means "
                "`PYTHON_JIT=1` was faster than `PYTHON_JIT=0` on the same binary."
            ),
            "",
            "| Target | Mode | Loops | Fibonacci | Sort | JSON | Objects | Strings |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for label, target in targets.items():
        for mode_name, mode in target.get("modes", {}).items():
            kernels = mode.get("pure_python", {}).get("kernels", {})
            lines.append(
                "| {label} | {mode} | {loops} | {fib} | {sort} | {json} | "
                "{objects} | {strings} |".format(
                    label=label,
                    mode=mode_name,
                    loops=_ms(_median(kernels, "loops")),
                    fib=_ms(_median(kernels, "fibonacci")),
                    sort=_ms(_median(kernels, "sort")),
                    json=_ms(_median(kernels, "json")),
                    objects=_ms(_median(kernels, "objects")),
                    strings=_ms(_median(kernels, "strings")),
                )
            )

    lines.extend(
        [
            "",
            "## Same-binary JIT deltas",
            "",
            "Each value is `(jit_on - jit_off) / jit_off`. Negative values favor the JIT.",
            "",
            "| Target | Startup | Cold agent wall | Cold agent task | Warm agent task | Pure Python wall | CPU-bound |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for label, target in targets.items():
        modes = target.get("modes", {})
        if "jit_on" not in modes or "jit_off" not in modes:
            continue
        on = modes["jit_on"]
        off = modes["jit_off"]
        lines.append(
            "| {label} | {startup} | {cold_wall} | {cold_task} | {warm} | {pure} | {cpu} |".format(
                label=label,
                startup=_pct(
                    _median(on.get("startup", {}), "startup"),
                    _median(off.get("startup", {}), "startup"),
                ),
                cold_wall=_pct(
                    _median(on.get("agent_cold", {}), "process_wall"),
                    _median(off.get("agent_cold", {}), "process_wall"),
                ),
                cold_task=_pct(
                    _median(on.get("agent_cold", {}), "task"),
                    _median(off.get("agent_cold", {}), "task"),
                ),
                warm=_pct(
                    _median(on.get("agent_warm", {}), "task"),
                    _median(off.get("agent_warm", {}), "task"),
                ),
                pure=_pct(
                    _median(on.get("pure_python", {}), "process_wall"),
                    _median(off.get("pure_python", {}), "process_wall"),
                ),
                cpu=_pct(
                    _median(on.get("cpu_bound", {}), "process_wall"),
                    _median(off.get("cpu_bound", {}), "process_wall"),
                ),
            )
        )

    lines.extend(
        [
            "",
            "## Cross-profile deltas",
            "",
            (
                "New `jit`/`jit-size` builds are compared with new `baseline`/`size` "
                "builds from the same commit and toolchain. Latency uses `jit_on` "
                "for JIT profiles. Negative values favor the JIT profile."
            ),
            "",
            (
                "| Pair | Core stripped | Prefix | Headless archive | Nano archive | "
                "Startup | Cold agent wall | Warm agent task | Pure Python wall | CPU-bound |"
            ),
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for jit_label, base_label in (("jit", "baseline"), ("jit-size", "size")):
        jit_target = targets.get(jit_label, {})
        base_target = targets.get(base_label, {})
        jit_mode = _mode(jit_target, "jit_on")
        base_mode = _mode(base_target, "default")
        jit_sizes = jit_target.get("sizes", {})
        base_sizes = base_target.get("sizes", {})
        jit_variants = jit_sizes.get("variants", {})
        base_variants = base_sizes.get("variants", {})
        lines.append(
            "| {jit} vs {base} | {core} | {prefix} | {headless} | {nano} | "
            "{startup} | {cold} | {warm} | {pure} | {cpu} |".format(
                jit=jit_label,
                base=base_label,
                core=_pct(
                    jit_sizes.get("core_stripped_bytes"),
                    base_sizes.get("core_stripped_bytes"),
                ),
                prefix=_pct(
                    jit_sizes.get("installed_total_bytes"),
                    base_sizes.get("installed_total_bytes"),
                ),
                headless=_pct(
                    jit_variants.get("headless", {}).get("archive_bytes"),
                    base_variants.get("headless", {}).get("archive_bytes"),
                ),
                nano=_pct(
                    jit_variants.get("nano", {}).get("archive_bytes"),
                    base_variants.get("nano", {}).get("archive_bytes"),
                ),
                startup=_pct(
                    _median(jit_mode.get("startup", {}), "startup"),
                    _median(base_mode.get("startup", {}), "startup"),
                ),
                cold=_pct(
                    _median(jit_mode.get("agent_cold", {}), "process_wall"),
                    _median(base_mode.get("agent_cold", {}), "process_wall"),
                ),
                warm=_pct(
                    _median(jit_mode.get("agent_warm", {}), "task"),
                    _median(base_mode.get("agent_warm", {}), "task"),
                ),
                pure=_pct(
                    _median(jit_mode.get("pure_python", {}), "process_wall"),
                    _median(base_mode.get("pure_python", {}), "process_wall"),
                ),
                cpu=_pct(
                    _median(jit_mode.get("cpu_bound", {}), "process_wall"),
                    _median(base_mode.get("cpu_bound", {}), "process_wall"),
                ),
            )
        )

    lines.extend(
        [
            "",
            "## Peak RSS",
            "",
            "| Target | Mode | Startup KiB | Agent cold KiB | Pure Python KiB | CPU-bound KiB |",
            "| --- | --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for label, target in targets.items():
        for mode_name, mode in target.get("modes", {}).items():
            rss = mode.get("rss_kib", {})
            lines.append(
                "| {label} | {mode} | {startup} | {agent} | {pure} | {cpu} |".format(
                    label=label,
                    mode=mode_name,
                    startup=rss.get("startup_kib"),
                    agent=rss.get("agent_cold_kib"),
                    pure=rss.get("pure_python_kib"),
                    cpu=rss.get("cpu_bound_kib"),
                )
            )

    lines.extend(
        [
            "",
            "## Agent-task JIT observation",
            "",
            (
                "The synthetic agent task checks `sys._jit.is_active()` in its edit "
                "loop. `false` means those checks did not observe the topmost frame "
                "in JIT code; it is not proof that no executor ran elsewhere."
            ),
            "",
            "| Target | Mode | Cold task observed JIT | Warm task observed JIT |",
            "| --- | --- | --- | --- |",
        ]
    )
    for label, target in targets.items():
        for mode_name, mode in target.get("modes", {}).items():
            lines.append(
                "| {label} | {mode} | {cold} | {warm} |".format(
                    label=label,
                    mode=mode_name,
                    cold=mode.get("agent_cold", {}).get("jit_active_observed_any"),
                    warm=mode.get("agent_warm", {}).get("jit_active_observed_any"),
                )
            )

    lines.extend(
        [
            "",
            "## Build and validation records",
            "",
            "| Target | Profile | Build status | Configure | Smoke gates |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for label, target in targets.items():
        profile = target.get("profile", label)
        prefix = Path(target.get("sizes", {}).get("prefix", ""))
        root = prefix.parents[3] if len(prefix.parents) >= 4 else args.build_root
        result_dir = root / "results" / "v3.14.9" / "linux-x86_64" / profile
        build = _read_json(result_dir / "build.json")
        tests = _read_json(result_dir / "tests.json")
        if not build and label.startswith("existing-"):
            result_dir = (
                args.existing_root / "results" / "v3.14.9" / "linux-x86_64" / profile
            )
            build = _read_json(result_dir / "build.json")
            tests = _read_json(result_dir / "tests.json")
        configure = " ".join(build.get("configure_flags", []))
        counts = tests.get("counts", {})
        gate_text = (
            f"{counts.get('pass', 0)} pass, {counts.get('fail', 0)} fail, "
            f"{counts.get('skip', 0)} skip"
            if counts
            else "n/a"
        )
        lines.append(
            f"| {label} | {profile} | {build.get('status', 'n/a')} | "
            f"`{configure}` | {gate_text} |"
        )

    lines.extend(
        [
            "",
            "## PyTorch CUDA",
            "",
            (
                "PyTorch runs in an isolated venv per JIT profile. The wheel is "
                "`torch-2.11.0+cu128`; the GPU test checks an 8192x8192 FP32 matmul, "
                "autograd, and an SGD update."
            ),
            "",
            (
                "| Profile | Torch | CUDA | Device | Matmul ms | Grad norms | "
                "Optimizer | pip check | GPU process observed |"
            ),
            "| --- | --- | --- | --- | ---: | --- | --- | --- | --- |",
        ]
    )
    for profile in ("jit", "jit-size"):
        torch_dir = args.torch_root / f"snugpy-jit-torch-{profile}"
        torch_log = torch_dir / "torch-cuda.log"
        torch_data = _read_json(torch_log)
        if not torch_data:
            lines.append(
                f"| {profile} | not run | n/a | n/a | n/a | n/a | n/a | n/a | n/a |"
            )
            continue
        pip_check_path = torch_dir / "pip-check.log"
        pip_check = (
            pip_check_path.read_text(encoding="utf-8", errors="replace").strip()
            if pip_check_path.is_file()
            else "n/a"
        )
        samples_path = torch_dir / "gpu-samples.log"
        samples = (
            samples_path.read_text(encoding="utf-8", errors="replace")
            if samples_path.is_file()
            else ""
        )
        observed = any(line[:1].isdigit() for line in samples.splitlines())
        grads = (
            f"x={_number(torch_data.get('x_grad_norm')):.4g}, "
            f"w={_number(torch_data.get('weight_grad_norm')):.4g}"
            if _number(torch_data.get("x_grad_norm")) is not None
            and _number(torch_data.get("weight_grad_norm")) is not None
            else "n/a"
        )
        lines.append(
            "| {profile} | {torch} | {cuda} | {device} | {matmul} | {grads} | "
            "{optimizer} | {pip} | {observed} |".format(
                profile=profile,
                torch=torch_data.get("torch", "n/a"),
                cuda=torch_data.get("torch_cuda", "n/a"),
                device=torch_data.get("device", "n/a"),
                matmul=_ms(
                    _number(torch_data.get("matmul_seconds")) * 1000.0
                    if _number(torch_data.get("matmul_seconds")) is not None
                    else None
                ),
                grads=grads,
                optimizer=torch_data.get("optimizer_step_ok", "n/a"),
                pip=pip_check.replace("|", r"\|") or "empty",
                observed=observed,
            )
        )

    lines.extend(
        [
            "",
            "## Notes",
            "",
            (
                "- `sys._jit.is_available()` and `sys._jit.is_enabled()` are recorded "
                "per mode. The pure-Python probe activates JIT code in the JIT builds."
            ),
            (
                "- The short agent task did not observe `sys._jit.is_active()` in its "
                "edit loop, so its timings should not be read as a JIT speedup claim."
            ),
            (
                "- The smoke gate failure is the same host toolchain gap seen in the "
                "existing baseline: `_tkinter` (missing X11 headers) and `_dbm` "
                "(missing ndbm header). Headless and nano package smoke do not require "
                "those modules."
            ),
            (
                "- `core_stripped_bytes` uses the fixed `_core_files()` predicate, "
                "which includes `libpython3.14.so.1.0` and excludes the 15 KB "
                "`libpython3.so` linker shim."
            ),
            (
                "- Existing baseline/size rows are read-only measurements of the "
                "2026-12-19 prefixes. Their nano archives are not present in the "
                "shared `dist/` directory, so those two cells are `n/a`."
            ),
            (
                "- `PYTHON_JIT=1 python -m test test_sys -m TestSysJIT` (3 tests) "
                "and `python -m test test_optimizer` (6 tests) pass on both JIT "
                "builds. Logs are under `results/v3.14.9/jit-logs/`."
            ),
            "",
        ]
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
