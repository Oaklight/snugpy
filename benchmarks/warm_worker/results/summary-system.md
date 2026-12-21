# Warm worker pool benchmark — 2026-12-21T19:58:30Z

- Host: Linux-6.18.68-2-lts-x86_64-with-glibc2.44; Intel(R) Core(TM) Ultra 7 155H; 22 logical CPUs
- Worker Python: `/usr/bin/python3`
- Version: 3.14.10 (main, Nov  4 2026, 18:21:50) [GCC 16.2.1 20260810]
- Load average: 0.62, 0.77, 2.05
- Worker files: `pool.py` b04cda6249d0b356, `worker.py` 64e596a5fe71126a, `workloads.py` 88ae912dba6314a2

## Cold and warm task latency

| Case | median ms | p95 ms | min ms | max ms |
|---|---:|---:|---:|---:|
| cold worker spawn | 26.935 | 31.638 | 23.024 | 33.527 |
| cold first task | 0.454 | 0.726 | 0.173 | 0.733 |
| cold spawn + first task | 27.441 | 31.814 | 23.424 | 34.004 |
| warm pool task | 0.046 | 0.067 | 0.040 | 0.254 |
| one-shot `python -s -c` | 13.582 | 16.353 | 9.820 | 16.714 |
| in-process `exec` (unsafe floor) | 0.009 | 0.010 | 0.009 | 0.053 |

Warm worker PIDs observed: [2139569] (30 tasks).

## Repeated tasks

200 distinct tasks on one warm worker: 23.961 ms total, 8347.0 tasks/s, median 0.066 ms, p95 0.376 ms. PIDs: [2139571].

## Stateful agent session (10 turns)

| Case | median ms | p95 ms | min ms | max ms |
|---|---:|---:|---:|---:|
| warm checkout session | 0.472 | 0.955 | 0.411 | 1.022 |
| cold worker session | 38.144 | 47.001 | 32.440 | 48.559 |

## Timeout and replacement

Budget: 200 ms; 10 timeout/recovery cycles.

| Case | median ms | p95 ms | min ms | max ms |
|---|---:|---:|---:|---:|
| timeout detection | 201.404 | 203.501 | 201.294 | 203.501 |
| replacement ready | 43.363 | 45.847 | 35.788 | 45.847 |
| first task on replacement | 0.477 | 0.666 | 0.277 | 0.666 |

