"""Warm CPython worker pool prototype.

This package is a research prototype, not a security sandbox. See
``benchmarks/warm_worker/README.md``.
"""

from __future__ import annotations

from benchmarks.warm_worker.pool import (
    PoolClosedError,
    TaskResult,
    WarmWorkerPool,
    WorkerSession,
    WorkerStartError,
)

__all__ = [
    "PoolClosedError",
    "TaskResult",
    "WarmWorkerPool",
    "WorkerSession",
    "WorkerStartError",
]
