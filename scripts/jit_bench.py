#!/usr/bin/env python3
"""Measure CPython JIT profiles on short agent tasks and pure-Python kernels.

The harness runs each target in fresh processes (cold tasks and startup) and
in one reused process (warm tasks). JIT builds are measured with PYTHON_JIT=1
and PYTHON_JIT=0 so the same binary provides an A/B control. Results are
written as JSON; no build tree is modified.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from snugpy_build.util import (
    find_python,
    iter_unique_regular_files,
    sha256_file,
)

from snugpy_build.metrics import (
    _core_files,
    _extension_predicate,
    _stdlib_predicate,
    _stdlib_root,
)


def _summary(values: Sequence[float]) -> dict[str, float | int | None]:
    if not values:
        return {"n": 0}
    ordered = sorted(values)
    rank = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return {
        "n": len(ordered),
        "min_ms": ordered[0] * 1000.0,
        "median_ms": statistics.median(ordered) * 1000.0,
        "mean_ms": statistics.fmean(ordered) * 1000.0,
        "p95_ms": ordered[rank] * 1000.0,
        "max_ms": ordered[-1] * 1000.0,
        "stdev_ms": (statistics.stdev(ordered) * 1000.0 if len(ordered) > 1 else 0.0),
    }


def _run(
    command: Sequence[str],
    *,
    env: dict[str, str],
    cwd: Path,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        list(command),
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(command)}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result


def _timed(
    command: Sequence[str],
    *,
    env: dict[str, str],
    cwd: Path,
    runs: int,
    warmup: int,
) -> tuple[list[float], list[str]]:
    for _ in range(warmup):
        _run(command, env=env, cwd=cwd)
    samples = []
    outputs = []
    for _ in range(runs):
        started = time.perf_counter()
        result = _run(command, env=env, cwd=cwd)
        samples.append(time.perf_counter() - started)
        outputs.append(result.stdout)
    return samples, outputs


def _runtime_env(
    prefix: Path,
    jit_mode: str,
    base: dict[str, str] | None = None,
) -> dict[str, str]:
    env = dict(base or os.environ)
    path_entries = [str(prefix / "bin")]
    if env.get("PATH"):
        path_entries.append(env["PATH"])
    env["PATH"] = os.pathsep.join(path_entries)
    library_entries = [str(prefix / "lib")]
    if env.get("LD_LIBRARY_PATH"):
        library_entries.append(env["LD_LIBRARY_PATH"])
    env["LD_LIBRARY_PATH"] = os.pathsep.join(library_entries)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if jit_mode == "jit_on":
        env["PYTHON_JIT"] = "1"
    elif jit_mode == "jit_off":
        env["PYTHON_JIT"] = "0"
    else:
        env.pop("PYTHON_JIT", None)
    return env


def _peak_rss(
    command: Sequence[str],
    *,
    env: dict[str, str],
    cwd: Path,
) -> int | None:
    time_binary = shutil.which("time")
    if time_binary is None:
        candidate = Path("/usr/bin/time")
        time_binary = str(candidate) if candidate.exists() else None
    if time_binary is None:
        return None
    result = subprocess.run(
        [time_binary, "-v", *command],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return None
    match = re.search(
        r"Maximum resident set size \(kbytes\):\s*(\d+)",
        result.stderr,
    )
    return int(match.group(1)) if match else None


def _strip_size(paths: Sequence[Path]) -> int | None:
    strip = shutil.which("strip")
    if strip is None:
        return None
    total = 0
    with tempfile.TemporaryDirectory(prefix="snugpy-jit-strip-") as directory:
        for index, path in enumerate(paths):
            destination = Path(directory) / f"{index}-{path.name}"
            shutil.copy2(path, destination)
            result = subprocess.run(
                [strip, "--strip-unneeded", str(destination)],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode != 0:
                return None
            total += destination.stat().st_size
    return total


def _archive_installed_bytes(archive: Path) -> int | None:
    """Return the regular-file bytes in a locally built archive."""

    try:
        with tempfile.TemporaryDirectory(prefix="snugpy-jit-archive-") as directory:
            with tarfile.open(archive, "r:*") as handle:
                try:
                    handle.extractall(directory, filter="data")
                except TypeError:
                    handle.extractall(directory)
            return sum(
                info.st_size for _, info in iter_unique_regular_files(Path(directory))
            )
    except (OSError, tarfile.TarError):
        return None


def _sizes(prefix: Path, profile: str) -> dict[str, Any]:
    python = find_python(prefix, "3.14.9")
    core = _core_files(prefix, "3.14.9")
    core_details = [
        {
            "path": str(path.relative_to(prefix)),
            "bytes": path.stat().st_size,
        }
        for path in core
    ]
    stdlib = _stdlib_root(prefix)
    extension_files = [
        path
        for path, _ in iter_unique_regular_files(
            stdlib,
            _extension_predicate(stdlib),
        )
    ]
    installed_bytes = sum(info.st_size for _, info in iter_unique_regular_files(prefix))
    stdlib_bytes = sum(
        info.st_size
        for _, info in iter_unique_regular_files(
            stdlib,
            _stdlib_predicate(stdlib),
        )
    )
    root = prefix.parents[3]
    result_dir = root / "results" / "v3.14.9" / "linux-x86_64" / profile
    package_path = result_dir / "package.json"
    package = {}
    if package_path.is_file():
        package = json.loads(package_path.read_text(encoding="utf-8"))
    variants = package.get("variants", {})
    archives: dict[str, Any] = {}
    dist = root / "dist"
    if dist.is_dir():
        pattern = f"snugpy-*-cpython3.14.9-linux-x86_64-{profile}-*.tar.xz"
        for archive in sorted(dist.glob(pattern)):
            variant = archive.name.rsplit(f"{profile}-", 1)[-1]
            variant = variant.removesuffix(".tar.xz")
            info = dict(variants.get(variant, {}))
            info.update(
                {
                    "archive": str(archive),
                    "archive_bytes": archive.stat().st_size,
                    "archive_sha256": sha256_file(archive),
                }
            )
            if info.get("installed_bytes") is None:
                info["installed_bytes"] = _archive_installed_bytes(archive)
            archives[variant] = info
    return {
        "prefix": str(prefix),
        "python": str(python),
        "core_files": core_details,
        "core_unstripped_bytes": sum(item["bytes"] for item in core_details),
        "core_stripped_bytes": _strip_size(core),
        "stdlib_source_data_bytes": stdlib_bytes,
        "native_extensions_bytes": sum(path.stat().st_size for path in extension_files),
        "native_extension_count": len(extension_files),
        "installed_total_bytes": installed_bytes,
        "package_metadata": str(package_path) if package_path.is_file() else None,
        "variants": archives,
    }


def _python_info(
    python: Path,
    *,
    env: dict[str, str],
    cwd: Path,
) -> dict[str, Any]:
    code = """
import json, sys, sysconfig
jit = getattr(sys, "_jit", None)
print(json.dumps({
    "version": sys.version,
    "executable": sys.executable,
    "config_args": sysconfig.get_config_var("CONFIG_ARGS"),
    "cflags": sysconfig.get_config_var("CFLAGS"),
    "jit_available": bool(jit and jit.is_available()),
    "jit_enabled": bool(jit and jit.is_enabled()),
}))
"""
    result = _run([str(python), "-c", code], env=env, cwd=cwd)
    return json.loads(result.stdout)


def _benchmark_mode(
    label: str,
    mode: str,
    prefix: Path,
    *,
    root: Path,
    runs: int,
    agent_runs: int,
    agent_warm_repeats: int,
    pure_runs: int,
    pure_scale: int,
    pure_repeat: int,
    cpu_runs: int,
) -> dict[str, Any]:
    python = find_python(prefix, "3.14.9")
    env = _runtime_env(prefix, mode)
    workloads = root / "benchmarks" / "workloads"
    agent_task = workloads / "agent_task.py"
    agent_fixture = workloads / "agent_task.json"
    pure_python = workloads / "pure_python.py"
    cpu_bound = workloads / "cpu_bound.py"

    info = _python_info(python, env=env, cwd=root)
    print(f"[{label}/{mode}] startup", flush=True)
    startup = {}
    for name, command in {
        "startup_s": [str(python), "-S", "-c", "pass"],
        "startup": [str(python), "-c", "pass"],
        "startup_imports": [
            str(python),
            "-c",
            "import asyncio, ssl, sqlite3",
        ],
    }.items():
        samples, _ = _timed(
            command,
            env=env,
            cwd=root,
            runs=runs,
            warmup=3,
        )
        startup[name] = _summary(samples)

    print(f"[{label}/{mode}] cold agent tasks", flush=True)
    cold_command = [
        str(python),
        str(agent_task),
        "--task",
        str(agent_fixture),
        "--repeat",
        "1",
    ]
    cold_wall, cold_output = _timed(
        cold_command,
        env=env,
        cwd=root,
        runs=agent_runs,
        warmup=2,
    )
    cold_task_seconds = []
    cold_activations = []
    cold_digests = set()
    for output in cold_output:
        payload = json.loads(output)
        cold_task_seconds.extend(payload["seconds"])
        cold_activations.append(bool(payload["result"]["jit_active_observed"]))
        cold_digests.add(payload["result"]["digest"])
    agent_cold = {
        "process_wall": _summary(cold_wall),
        "task": _summary(cold_task_seconds),
        "jit_active_observed_any": any(cold_activations),
        "jit_active_by_run": cold_activations,
        "digests": sorted(cold_digests),
    }

    print(f"[{label}/{mode}] warm agent tasks", flush=True)
    warm_command = [
        str(python),
        str(agent_task),
        "--task",
        str(agent_fixture),
        "--repeat",
        str(agent_warm_repeats),
    ]
    warm_wall, warm_output = _timed(
        warm_command,
        env=env,
        cwd=root,
        runs=3,
        warmup=1,
    )
    warm_runs = [json.loads(output) for output in warm_output]
    warm_task_seconds = [
        seconds for payload in warm_runs for seconds in payload["seconds"]
    ]
    warm_activations = [
        bool(payload["result"]["jit_active_observed"]) for payload in warm_runs
    ]
    agent_warm = {
        "process_wall": _summary(warm_wall),
        "task": _summary(warm_task_seconds),
        "first5_median_ms": statistics.median(
            statistics.median(payload["seconds"][:5]) for payload in warm_runs
        )
        * 1000.0,
        "last5_median_ms": statistics.median(
            statistics.median(payload["seconds"][-5:]) for payload in warm_runs
        )
        * 1000.0,
        "jit_active_observed_any": any(warm_activations),
        "jit_active_by_repeat": [
            activation
            for payload in warm_runs
            for activation in payload["jit_active_by_repeat"]
        ],
    }

    print(f"[{label}/{mode}] pure Python kernels", flush=True)
    pure_command = [
        str(python),
        str(pure_python),
        "--scale",
        str(pure_scale),
        "--repeat",
        str(pure_repeat),
    ]
    pure_wall, pure_output = _timed(
        pure_command,
        env=env,
        cwd=root,
        runs=pure_runs,
        warmup=1,
    )
    kernel_seconds: dict[str, list[float]] = {}
    kernel_checksums: dict[str, set[int]] = {}
    pure_jit = []
    for output in pure_output:
        payload = json.loads(output)
        pure_jit.append(payload["jit"])
        for name, kernel in payload["kernels"].items():
            kernel_seconds.setdefault(name, []).extend(kernel["seconds"])
            kernel_checksums.setdefault(name, set()).add(kernel["checksum"])
    pure = {
        "process_wall": _summary(pure_wall),
        "kernels": {name: _summary(values) for name, values in kernel_seconds.items()},
        "checksums": {
            name: sorted(values) for name, values in kernel_checksums.items()
        },
        "jit_probe": pure_jit[-1] if pure_jit else {},
        "jit_active_any": any(bool(item.get("active")) for item in pure_jit),
    }

    print(f"[{label}/{mode}] cpu_bound and RSS", flush=True)
    cpu_command = [str(python), str(cpu_bound)]
    cpu_wall, _ = _timed(
        cpu_command,
        env=env,
        cwd=root,
        runs=cpu_runs,
        warmup=1,
    )
    rss = {
        "startup_kib": _peak_rss(
            [str(python), "-c", "pass"],
            env=env,
            cwd=root,
        ),
        "agent_cold_kib": _peak_rss(cold_command, env=env, cwd=root),
        "pure_python_kib": _peak_rss(pure_command, env=env, cwd=root),
        "cpu_bound_kib": _peak_rss(cpu_command, env=env, cwd=root),
    }
    return {
        "python_info": info,
        "startup": startup,
        "agent_cold": agent_cold,
        "agent_warm": agent_warm,
        "pure_python": pure,
        "cpu_bound": {"process_wall": _summary(cpu_wall)},
        "rss_kib": rss,
    }


def _parse_extra_target(value: str) -> tuple[str, Path]:
    if "=" not in value:
        raise argparse.ArgumentTypeError(
            f"--extra-target must be label=prefix, got {value!r}"
        )
    label, prefix = value.split("=", 1)
    return label, Path(prefix)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--profiles",
        default="baseline,size,jit,jit-size",
        help="comma-separated profiles under out/v3.14.9/linux-x86_64",
    )
    parser.add_argument(
        "--extra-target",
        action="append",
        type=_parse_extra_target,
        default=[],
        help="additional label=prefix target; may be repeated",
    )
    parser.add_argument("--runs", type=int, default=21)
    parser.add_argument("--agent-runs", type=int, default=21)
    parser.add_argument("--agent-warm-repeats", type=int, default=20)
    parser.add_argument("--pure-runs", type=int, default=7)
    parser.add_argument("--pure-scale", type=int, default=3)
    parser.add_argument("--pure-repeat", type=int, default=3)
    parser.add_argument("--cpu-runs", type=int, default=7)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    root = args.root.resolve()
    targets: list[tuple[str, Path]] = []
    for profile in args.profiles.split(","):
        profile = profile.strip()
        if profile:
            targets.append(
                (
                    profile,
                    root / "out" / "v3.14.9" / "linux-x86_64" / profile,
                )
            )
    targets.extend(args.extra_target)

    llvm_dir = Path(os.environ.get("SNUGPY_JIT_TOOLS_PREFIX", "/tmp/snugpy-jit-tools"))
    llvm = {}
    for tool in ("clang", "llvm-readobj", "llvm-objdump"):
        path = llvm_dir / "bin" / tool
        if path.exists():
            result = subprocess.run(
                [str(path), "--version"],
                capture_output=True,
                text=True,
                check=False,
            )
            lines = result.stdout.splitlines()
            llvm[tool] = next(
                (line for line in lines if "version" in line.lower()),
                lines[0] if lines else "",
            )
    commit = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()

    results: dict[str, Any] = {
        "schema_version": 1,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": platform.node(),
        "platform": platform.platform(),
        "repo": str(root),
        "commit": commit,
        "llvm_toolchain": llvm,
        "parameters": {
            "runs": args.runs,
            "agent_runs": args.agent_runs,
            "agent_warm_repeats": args.agent_warm_repeats,
            "pure_runs": args.pure_runs,
            "pure_scale": args.pure_scale,
            "pure_repeat": args.pure_repeat,
            "cpu_runs": args.cpu_runs,
        },
        "targets": {},
    }
    failures = []
    for label, prefix in targets:
        if not prefix.is_dir():
            failures.append(f"{label}: prefix missing: {prefix}")
            continue
        profile = prefix.name
        print(f"[{label}] sizes from {prefix}", flush=True)
        target: dict[str, Any] = {
            "label": label,
            "profile": profile,
            "sizes": _sizes(prefix, profile),
            "modes": {},
        }
        try:
            probe_env = _runtime_env(prefix, "default")
            probe = _python_info(
                find_python(prefix, "3.14.9"),
                env=probe_env,
                cwd=root,
            )
            modes = ["jit_on", "jit_off"] if probe.get("jit_available") else ["default"]
            for mode in modes:
                target["modes"][mode] = _benchmark_mode(
                    label,
                    mode,
                    prefix,
                    root=root,
                    runs=args.runs,
                    agent_runs=args.agent_runs,
                    agent_warm_repeats=args.agent_warm_repeats,
                    pure_runs=args.pure_runs,
                    pure_scale=args.pure_scale,
                    pure_repeat=args.pure_repeat,
                    cpu_runs=args.cpu_runs,
                )
        except (OSError, RuntimeError, TypeError, ValueError, KeyError) as error:
            # Record one failed target and continue with the others.
            target["error"] = str(error)
            failures.append(f"{label}: {error}")
        results["targets"][label] = target

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(results, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {args.output}", flush=True)
    if failures:
        for failure in failures:
            print(f"FAILED {failure}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
