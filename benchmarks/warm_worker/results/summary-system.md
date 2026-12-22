# Warm worker pool benchmark — 2026-12-22T00:23:14Z

- Host: Linux-6.18.68-2-lts-x86_64-with-glibc2.44; Intel(R) Core(TM) Ultra 7 155H; 22 logical CPUs
- Worker Python: `/usr/bin/python3`
- Version: 3.14.10 (main, Nov  4 2026, 18:21:50) [GCC 16.2.1 20260810]
- Load average: 0.71, 1.36, 1.28
- Worker files: `pool.py` 9d6707d47b3f3085, `worker.py` ca51bbf8c7a168f6, `workloads.py` 88ae912dba6314a2

## Cold and warm task latency

| Case | median ms | p95 ms | min ms | max ms |
|---|---:|---:|---:|---:|
| cold worker spawn | 31.027 | 38.296 | 26.806 | 43.849 |
| cold first task | 0.497 | 0.745 | 0.175 | 0.790 |
| cold spawn + first task | 31.623 | 38.506 | 26.988 | 44.238 |
| warm pool task | 0.067 | 0.420 | 0.062 | 0.586 |
| one-shot `python -s -c` | 9.149 | 13.836 | 8.057 | 13.862 |
| in-process `exec` (unsafe floor) | 0.008 | 0.008 | 0.007 | 0.078 |

Warm worker PIDs observed: [2927721] (30 tasks).

## Repeated tasks

200 distinct tasks on one warm worker: 13.615 ms total, 14689.6 tasks/s, median 0.063 ms, p95 0.080 ms. PIDs: [2927722].

## Stateful agent session (10 turns)

| Case | median ms | p95 ms | min ms | max ms |
|---|---:|---:|---:|---:|
| warm checkout session | 0.461 | 0.517 | 0.438 | 0.557 |
| cold worker session | 38.018 | 46.677 | 35.224 | 46.976 |

## Timeout and replacement

Budget: 200 ms; 10 timeout/recovery cycles.

| Case | median ms | p95 ms | min ms | max ms |
|---|---:|---:|---:|---:|
| timeout detection | 201.456 | 203.568 | 201.368 | 203.568 |
| replacement ready | 40.493 | 46.449 | 35.236 | 46.449 |
| first task on replacement | 0.524 | 0.808 | 0.238 | 0.808 |

