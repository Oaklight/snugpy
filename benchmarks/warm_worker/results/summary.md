# Warm worker pool benchmark — 2026-12-22T00:23:09Z

- Host: Linux-6.18.68-2-lts-x86_64-with-glibc2.44; Intel(R) Core(TM) Ultra 7 155H; 22 logical CPUs
- Worker Python: `/tmp/snugpy-runtime/snugpy-cpython3.14.9-linux-x86_64-static-lean-runtime/bin/python3`
- Version: 3.14.9 (main, Nov 27 2026, 03:46:27) [Clang 23.1.6 (https://github.com/conda-forge/clangdev-feedstock 2607ad814147f37
- Load average: 0.69, 1.37, 1.28
- Worker files: `pool.py` 9d6707d47b3f3085, `worker.py` ca51bbf8c7a168f6, `workloads.py` 88ae912dba6314a2

## Cold and warm task latency

| Case | median ms | p95 ms | min ms | max ms |
|---|---:|---:|---:|---:|
| cold worker spawn | 39.948 | 43.461 | 32.086 | 44.067 |
| cold first task | 0.444 | 0.739 | 0.242 | 0.819 |
| cold spawn + first task | 40.432 | 43.977 | 32.754 | 44.546 |
| warm pool task | 0.095 | 0.410 | 0.090 | 0.491 |
| one-shot `python -s -c` | 10.449 | 14.113 | 8.024 | 17.426 |
| in-process `exec` (unsafe floor) | 0.007 | 0.007 | 0.007 | 0.064 |

Warm worker PIDs observed: [2927524] (30 tasks).

## Repeated tasks

200 distinct tasks on one warm worker: 23.707 ms total, 8436.2 tasks/s, median 0.099 ms, p95 0.215 ms. PIDs: [2927525].

## Stateful agent session (10 turns)

| Case | median ms | p95 ms | min ms | max ms |
|---|---:|---:|---:|---:|
| warm checkout session | 0.764 | 0.836 | 0.667 | 0.865 |
| cold worker session | 47.305 | 54.038 | 39.757 | 66.693 |

## Timeout and replacement

Budget: 200 ms; 10 timeout/recovery cycles.

| Case | median ms | p95 ms | min ms | max ms |
|---|---:|---:|---:|---:|
| timeout detection | 201.450 | 203.504 | 201.344 | 203.504 |
| replacement ready | 34.268 | 41.166 | 32.748 | 41.166 |
| first task on replacement | 0.596 | 0.703 | 0.250 | 0.703 |

