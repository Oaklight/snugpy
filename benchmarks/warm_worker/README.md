# Warm CPython worker pool prototype

Status: 已完成 (prototype, tests, benchmark); 已验证 (15 unit tests and a
local cold/warm benchmark on 2026-12-21). Scope: this directory and
`tests/test_warm_worker.py` on branch `feature/warm-worker-pool-20261221`.
The benchmark ran on one Linux host; other hosts are 未验证. This is research
tooling. It does not add a sandbox to SnugPy.

## This is not a security sandbox

Workers are ordinary CPython subprocesses with the OS authority of the user
that started them. Task code can read and write files, open network
connections, read the environment, spawn processes, and call `ctypes`.

The pool does not restrict imports, builtins, filesystem, network, syscalls,
memory, CPU time, or process count. `reset` clears Python globals between
tasks; it is a cleanliness feature, not isolation. In-process Python
restrictions such as restricted builtins or audit hooks are not a security
boundary either, and this prototype does not use them.

Use an external boundary for untrusted code: a container, a VM, or the
bubblewrap T2 policy in the Monty comparison benchmark. Do not treat this
prototype as a safe runner for model-generated code.

## What it implements

- Persistent CPython workers: one process serves many requests.
- Line-delimited JSON request/response over stdin/stdout.
- A private protocol descriptor, so `os.write(1, ...)` and `os.write(2, ...)`
  cannot corrupt framing. Python-level `print` is captured.
- `pool.run(code, timeout=...)`: one short task on any idle worker. Globals are
  reset before reuse.
- `pool.checkout()`: a stateful session pinned to one worker, used for the
  ten-turn agent workload.
- Wall-clock timeout and cross-thread `cancel()`. Both hard-kill the worker;
  the pool starts a replacement. Results carry `timed_out` or `cancelled`.
- `TaskResult` with `ok`, `stdout`, `stderr`, `error`, `message`, `traceback`,
  `worker_pid`, and `elapsed_ms`.
- Thread-safe checkout with a `LifoQueue`, so sequential tasks reuse the most
  recent worker.

### Protocol

Parent to worker:

```json
{"id": 1, "op": "exec", "code": "print(1 + 1)"}
{"id": 2, "op": "reset"}
{"id": 3, "op": "shutdown"}
```

Worker to parent:

```json
{"event": "ready", "pid": 1234}
{"event": "done", "id": 1, "ok": true, "stdout": "2\n", "stderr": ""}
{"event": "done", "id": 1, "ok": false, "stdout": "", "stderr": "",
 "error": "ZeroDivisionError", "message": "division by zero",
 "traceback": "Traceback ..."}
```

One request is in flight per worker. There is no streaming output: stdout and
stderr arrive with the final response. Task code that calls `input()` gets
EOF, not the protocol pipe.

## Files

| File | Purpose |
|---|---|
| `worker.py` | Persistent worker process and JSON protocol. |
| `pool.py` | `WarmWorkerPool`, `WorkerSession`, `TaskResult`, timeout/cancel. |
| `workloads.py` | Short agent workloads copied from the Monty comparison. |
| `run_benchmark.py` | Cold/warm, repeated-task, session, and timeout benchmark. |
| `summarize.py` | Render benchmark JSON as Markdown. |
| `results/` | Raw JSON and generated summaries from this host. |

## Tests

From the repository root, with Python 3.10+:

```bash
python3 -m unittest discover -s tests -p 'test_warm_worker.py' -v
python3 -m unittest discover -s tests -v
```

The 15 tests cover stdout/stderr capture, state across checkout turns, reset
between `run` calls, exceptions, syntax errors, `input()` isolation, large
output, direct fd writes, timeout recovery, repeated timeouts, cross-thread
cancellation, worker reuse, pool capacity, process cleanup, and startup
failure. They use `sys.executable`; no SnugPy build is required.

On this host conda is not installed, so the tests ran with system Python
3.14.10. Result: 已验证: `python3 -m unittest discover -s tests -p
'test_warm_worker.py' -v` — 15 tests, OK.

## Reproduce the benchmark

Extract the SnugPy runtime once:

```bash
mkdir -p /tmp/snugpy-runtime
tar -xJf dist/snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime.tar.xz \
  -C /tmp/snugpy-runtime
```

Run from the repository root:

```bash
python3 benchmarks/warm_worker/run_benchmark.py \
  --python /tmp/snugpy-runtime/snugpy-cpython3.14.9-linux-x86_64-static-lean-runtime/bin/python3 \
  --output benchmarks/warm_worker/results/local-snugpy.json \
  --rounds 30 --repeat 200
python3 benchmarks/warm_worker/summarize.py \
  benchmarks/warm_worker/results/local-snugpy.json \
  > benchmarks/warm_worker/results/summary.md
```

For a system-CPython comparison, pass `--python /usr/bin/python3` and a
separate output path. `--quick` runs 5 rounds and 20 repeated tasks.

## Local results

Host: Linux 6.18.68, Intel Core Ultra 7 155H, 22 logical CPUs, load average
0.56/0.77/2.06. Workers: SnugPy CPython 3.14.9 `static-lean`; driver: system
Python 3.14.10. Medians of 30 rounds unless noted.

| Case | median ms | p95 ms |
|---|---:|---:|
| cold worker spawn | 32.013 | 36.988 |
| cold first task | 0.433 | 0.664 |
| cold spawn + first task | 32.477 | 37.464 |
| warm pool task | 0.077 | 0.615 |
| one-shot `python -s -c` | 11.885 | 13.428 |
| in-process `exec` (unsafe floor) | 0.018 | 0.020 |
| warm 10-turn session | 0.705 | 1.271 |
| cold 10-turn session | 41.339 | 47.608 |
| timeout detection (200 ms budget) | 201.438 | 203.579 |
| replacement ready after timeout | 32.090 | 35.916 |
| first task on replacement | 0.569 | 0.922 |

200 distinct repeated tasks on one warm worker took 21.030 ms total
(9,510.2 tasks/s; median 0.091 ms, p95 0.198 ms). All 30 warm trivial tasks
used one PID; all 200 repeated tasks used one PID.

System CPython 3.14.10 on the same host: cold spawn 26.935 ms, warm task
0.046 ms, warm 10-turn session 0.472 ms. Raw data:
`results/local-system.json` and `results/summary-system.md`.

Raw JSON is gitignored because it is host-specific; the two `summary*.md`
files are the tracked record. The commands above regenerate both.

The warm path is about 420x faster than cold spawn plus first task on this
host. The first task after a timeout pays a new worker spawn; the pool does
not hide that cost.

## Limitations

- POSIX only. `select` on pipes does not work on Windows; tests skip there.
- Capture is at `sys.stdout`/`sys.stderr`. Direct fd writes are discarded, not
  captured. There is no output size limit, so a task can exhaust worker
  memory by printing.
- Timeout is wall-clock only. A task can allocate memory or spawn processes
  before the deadline; the pool has no rlimit, cgroup, or pid-count control.
- Timeout and cancellation kill the worker and lose its session. Replacement
  is a cold start.
- `pool.run` has no session affinity. Use `checkout()` for stateful turns.
- Reset clears globals, not imported modules, filesystem changes, environment
  changes, or other side effects.
- One outstanding request per worker; no output streaming; no async API.
- The benchmark is a single unpinned host. It shows the shape of cold/warm
  cost, not publication-quality latency. Re-run on an idle host and pin CPUs
  before drawing performance conclusions.

## Relation to the Monty comparison

The `research/monty-20261221` branch compares Monty 1.7.0 with SnugPy CPython
and proposes a P1 persistent CPython session worker. This prototype reuses
that benchmark's workload shapes (`workloads.py`) and its line-delimited JSON
worker pattern (`benchmarks/monty_agent/cpython_worker.py`).

Differences from the benchmark worker: a dedicated protocol descriptor,
`reset`, stdin isolation, parent-side timeout, cross-thread cancellation, and
worker replacement. The measured warm ten-turn session (0.705 ms) is in the
same range as the minimal worker in the Monty report (1.05 ms), but this
prototype runs bare processes only. It does not run under the T2 bubblewrap
policy and does not satisfy that report's P1 acceptance criterion, which
requires T2.

## Delivery

Isolated worktree: `/home/pding/projects/snugpy-warm-worker`. Branch:
`feature/warm-worker-pool-20261221`, created from `main`. No files on `main`
were changed. The branch is committed locally; it is not pushed and no PR was
created.