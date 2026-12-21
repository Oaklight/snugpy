# Warm worker pool benchmark — 2026-12-21T19:58:25Z

- Host: Linux-6.18.68-2-lts-x86_64-with-glibc2.44; Intel(R) Core(TM) Ultra 7 155H; 22 logical CPUs
- Worker Python: `/tmp/snugpy-runtime/snugpy-cpython3.14.9-linux-x86_64-static-lean-runtime/bin/python3`
- Version: 3.14.9 (main, Nov 27 2026, 03:46:27) [Clang 23.1.6 (https://github.com/conda-forge/clangdev-feedstock 2607ad814147f37
- Load average: 0.56, 0.77, 2.06
- Worker files: `pool.py` b04cda6249d0b356, `worker.py` 64e596a5fe71126a, `workloads.py` 88ae912dba6314a2

## Cold and warm task latency

| Case | median ms | p95 ms | min ms | max ms |
|---|---:|---:|---:|---:|
| cold worker spawn | 32.013 | 36.988 | 27.706 | 40.608 |
| cold first task | 0.433 | 0.664 | 0.192 | 0.742 |
| cold spawn + first task | 32.477 | 37.464 | 28.124 | 41.015 |
| warm pool task | 0.077 | 0.615 | 0.065 | 0.653 |
| one-shot `python -s -c` | 11.885 | 13.428 | 8.337 | 13.928 |
| in-process `exec` (unsafe floor) | 0.018 | 0.020 | 0.007 | 0.083 |

Warm worker PIDs observed: [2139229] (30 tasks).

## Repeated tasks

200 distinct tasks on one warm worker: 21.030 ms total, 9510.2 tasks/s, median 0.091 ms, p95 0.198 ms. PIDs: [2139230].

## Stateful agent session (10 turns)

| Case | median ms | p95 ms | min ms | max ms |
|---|---:|---:|---:|---:|
| warm checkout session | 0.705 | 1.271 | 0.630 | 1.702 |
| cold worker session | 41.339 | 47.608 | 36.201 | 49.906 |

## Timeout and replacement

Budget: 200 ms; 10 timeout/recovery cycles.

| Case | median ms | p95 ms | min ms | max ms |
|---|---:|---:|---:|---:|
| timeout detection | 201.438 | 203.579 | 201.351 | 203.579 |
| replacement ready | 32.090 | 35.916 | 27.871 | 35.916 |
| first task on replacement | 0.569 | 0.922 | 0.284 | 0.922 |

