#!/usr/bin/env python3
"""Deterministic pure-Python workloads for JIT and interpreter measurements.

Each kernel returns a checksum so the interpreter cannot discard the work.
Durations are measured inside the target interpreter and emitted as JSON.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable


def kernel_loops(scale: int) -> int:
    total = 0
    for number in range(1_500_000 * scale):
        total += (number * number) % 7
    return total


def kernel_fibonacci(scale: int) -> int:
    def fib(number: int) -> int:
        if number < 2:
            return number
        return fib(number - 1) + fib(number - 2)

    return sum(fib(27) for _ in range(6 * scale))


def kernel_sort(scale: int) -> int:
    state = 123456789
    values = []
    for _ in range(120_000 * scale):
        state = (1103515245 * state + 12345) & 0x7FFFFFFF
        values.append(state)
    ordered = sorted(values)
    return sum(ordered[::1000])


def kernel_json(scale: int) -> int:
    records = [
        {
            "id": number,
            "name": f"item-{number}",
            "values": [number, number + 1, number + 2],
            "ok": True,
        }
        for number in range(1500)
    ]
    text = ""
    loaded = []
    for _ in range(15 * scale):
        text = json.dumps(records, sort_keys=True)
        loaded = json.loads(text)
    return len(text) + len(loaded)


def kernel_objects(scale: int) -> int:
    class Point:
        __slots__ = ("x", "y")

        def __init__(self, x: int, y: int) -> None:
            self.x = x
            self.y = y

        def move(self, dx: int, dy: int) -> None:
            self.x += dx
            self.y += dy

        def distance_squared(self, x: int, y: int) -> int:
            return (self.x - x) ** 2 + (self.y - y) ** 2

    points = [Point(number % 100, number % 50) for number in range(10_000)]
    total = 0
    for _ in range(20 * scale):
        for point in points:
            point.move(1, 2)
            total += point.distance_squared(5, 7)
    return total


def kernel_strings(scale: int) -> int:
    lines = [
        f"src/module_{number % 37}.py|function_{number}|value={number * 3}"
        for number in range(10_000)
    ]
    text = ""
    parsed = []
    for _ in range(10 * scale):
        parsed = [line.split("|") for line in lines]
        text = "\n".join("|".join(fields) for fields in parsed)
    return len(text) + len(parsed)


KERNELS: dict[str, Callable[[int], int]] = {
    "loops": kernel_loops,
    "fibonacci": kernel_fibonacci,
    "sort": kernel_sort,
    "json": kernel_json,
    "objects": kernel_objects,
    "strings": kernel_strings,
}


def jit_info() -> dict[str, object]:
    info: dict[str, object] = {
        "available": False,
        "enabled": False,
        "active": False,
        "tier2_threshold": None,
        "first_active_iteration": None,
    }
    jit = getattr(sys, "_jit", None)
    if jit is None:
        return info
    info["available"] = bool(jit.is_available())
    info["enabled"] = bool(jit.is_enabled())
    if not info["enabled"]:
        return info
    try:
        import _testinternalcapi

        threshold = int(_testinternalcapi.TIER2_THRESHOLD)
    except (ImportError, AttributeError, ValueError):
        threshold = 64
    info["tier2_threshold"] = threshold
    observed: list[int] = []

    def hot_loop() -> None:
        for iteration in range(threshold + 4):
            if sys._jit.is_active():
                observed.append(iteration)

    hot_loop()
    info["active"] = bool(observed)
    info["first_active_iteration"] = observed[0] if observed else None
    return info


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale", type=int, default=1)
    parser.add_argument("--repeat", type=int, default=2)
    parser.add_argument(
        "--probe",
        action="store_true",
        help="run only the JIT activation probe",
    )
    args = parser.parse_args()
    if args.scale < 1 or args.repeat < 1:
        raise SystemExit("scale and repeat must be positive")

    if args.probe:
        print(json.dumps({"jit": jit_info()}, sort_keys=True))
        return

    results: dict[str, object] = {}
    for name, kernel in KERNELS.items():
        durations = []
        checksum = 0
        for _ in range(args.repeat):
            started = time.perf_counter()
            checksum = kernel(args.scale)
            durations.append(time.perf_counter() - started)
        results[name] = {"seconds": durations, "checksum": checksum}

    print(
        json.dumps(
            {
                "python": sys.version.split()[0],
                "executable": sys.executable,
                "scale": args.scale,
                "repeat": args.repeat,
                "kernels": results,
                "jit": jit_info(),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
