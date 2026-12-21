# Benchmark summary — 2026-12-21T20:02:27Z

- Host: Linux-6.18.68-2-lts-x86_64-with-glibc2.44; Intel(R) Core(TM) Ultra 7 155H; 22 logical CPUs
- SnugPy: 3.14.9 (main, Nov 27 2026, 03:46:27) [Clang 23.1.6 (https://github.com/conda-forge/clangdev-feedstock 2607ad814147f37
- Monty: 1.7.0; bwrap: bubblewrap 0.13.1
- Generated from the local raw JSON, which is gitignored because it contains host paths and process metadata.

## Startup / new sandbox

| Tier / workload | median ms | p95 ms | min ms | max ms |
|---|---:|---:|---:|---:|
| cpython_inprocess_exec_unsafe | 0.015 | 0.016 | 0.010 | 0.122 |
| cpython_one_shot_bwrap_snugpy | 16.488 | 18.311 | 14.148 | 18.311 |
| cpython_one_shot_snugpy | 11.612 | 13.770 | 7.880 | 13.770 |
| cpython_one_shot_system | 10.049 | 12.501 | 8.071 | 12.501 |
| cpython_worker_spawn_bwrap_snugpy | 44.370 | 46.961 | 39.660 | 46.961 |
| cpython_worker_spawn_snugpy | 36.906 | 44.463 | 32.988 | 44.463 |
| cpython_worker_spawn_system | 28.277 | 39.827 | 24.282 | 39.827 |
| monty_bwrap_worker_new_pool | 8.782 | 9.519 | 8.246 | 9.519 |
| monty_bwrap_worker_warm_checkout | 0.606 | 0.747 | 0.325 | 0.747 |
| monty_fresh_worker_per_checkout | 1.953 | 3.829 | 1.371 | 3.829 |
| monty_new_pool | 2.538 | 5.982 | 2.198 | 5.982 |
| monty_warm_checkout | 0.429 | 0.979 | 0.260 | 0.979 |

## Agent session (10 stateful turns)

| Tier / workload | median ms | p95 ms | min ms | max ms |
|---|---:|---:|---:|---:|
| cpython_bwrap_replay_snugpy | 179.127 | 186.193 | 169.694 | 186.193 |
| cpython_inprocess_exec_unsafe | 0.150 | 0.406 | 0.134 | 0.590 |
| cpython_one_shot_replay_snugpy | 139.917 | 158.581 | 135.663 | 158.581 |
| cpython_one_shot_replay_system | 128.422 | 133.933 | 122.304 | 133.933 |
| cpython_worker_bwrap_session_snugpy | 44.332 | 50.923 | 39.645 | 50.923 |
| cpython_worker_bwrap_warm_session_snugpy | 0.707 | 1.316 | 0.620 | 1.316 |
| cpython_worker_spawn_plus_session_snugpy | 41.098 | 46.894 | 36.650 | 46.894 |
| cpython_worker_spawn_plus_session_system | 33.184 | 38.456 | 27.828 | 38.456 |
| cpython_worker_warm_session_snugpy | 0.531 | 1.316 | 0.518 | 1.316 |
| cpython_worker_warm_session_system | 0.485 | 1.661 | 0.422 | 1.661 |
| monty_pool_new_per_session | 2.976 | 4.922 | 2.712 | 4.922 |
| monty_warm_session | 0.600 | 0.896 | 0.524 | 0.896 |

## Compute (warm interpreter)

| Workload | Monty ms | SnugPy CPython ms | system CPython ms |
|---|---:|---:|---:|
| fib24 | 10.019 | 5.665 | 3.511 |
| json_roundtrip_2000 | 2.754 | 4.163 | 2.666 |
| regex_40k | 1.182 | 1.519 | 1.299 |
| row_agg_100k | 27.319 | 23.220 | 15.692 |
| string_parse_5k | 4.589 | 3.890 | 2.561 |

## Host calls / serialization

| Case | Monty ms | CPython worker ms | in-process ms |
|---|---:|---:|---:|
| n=100 | 7.061 | 2.350 | 0.022 |
| n=1000 | 68.258 | 21.786 | 0.091 |
| echo bytes=0 | 0.207 | 0.147 | — |
| echo bytes=1024 | 0.459 | 0.135 | — |
| echo bytes=102400 | 1.030 | 0.959 | — |
| echo bytes=1048576 | 3.405 | 8.045 | — |

## Density

| N workers | Monty spawn ms | Monty run ms | Monty KiB/worker | CPython spawn ms | CPython run ms | CPython KiB/worker |
|---|---:|---:|---:|---:|---:|---:|
| n=1 | 0.674 | 2.657 | 9076 | 29.566 | 0.140 | 12248 |
| n=4 | 2.179 | 3.555 | 9006 | 117.231 | 1.502 | 12237 |
| n=16 | 59.475 | 7.573 | 9157 | 455.862 | 5.414 | 12250 |

## Import matrix (fresh session/process per module)

| Module | Monty | SnugPy CPython |
|---|---|---|
| asyncio | True | True |
| base64 | True | True |
| collections | True | True |
| contextlib | False | True |
| csv | True | True |
| ctypes | False | True |
| dataclasses | True | True |
| datetime | True | True |
| decimal | True | True |
| enum | False | True |
| functools | True | True |
| hashlib | True | True |
| inspect | False | True |
| itertools | True | True |
| json | True | True |
| logging | False | True |
| math | True | True |
| multiprocessing | False | True |
| numpy | False | False |
| os | True | True |
| pandas | False | False |
| pathlib | True | True |
| pydantic | False | False |
| random | True | True |
| re | True | True |
| requests | False | False |
| shutil | False | True |
| socket | False | True |
| statistics | True | True |
| struct | False | True |
| subprocess | False | True |
| sys | True | True |
| tempfile | False | True |
| threading | False | True |
| time | True | True |
| tomllib | True | True |
| traceback | False | True |
| typing | True | True |
| urllib | False | True |
| uuid | False | True |

## Import startup (fresh interpreter / new pool)

| Module | SnugPy one-shot ms | SnugPy import ok | Monty new pool ms | Monty import ok |
|---|---:|---|---:|---|
| asyncio | 65.597 | True | 2.582 | True |
| ctypes | 17.608 | True | 2.775 | False |
| dataclasses | 30.606 | True | 3.273 | True |
| enum | 16.308 | True | 3.416 | False |
| json | 18.032 | True | 3.486 | True |
| numpy | 48.750 | False | 3.263 | False |
| sqlite3 | 18.338 | True | 3.628 | False |
| ssl | 20.955 | True | 3.930 | False |
| traceback | 36.153 | True | 3.793 | False |

## Monty session snapshot

| Metric | Value |
|---|---:|
| dump_bytes | 1185 |
| dump_ms | 0.1042 |
| restore_plus_feed_ms | 0.3141 |
| restored_output | 42 |

## Limit enforcement

| Case | elapsed ms | outcome |
|---|---:|---|
| cpython_RLIMIT_AS_64MB | 37.749 | rc=1 |
| cpython_RLIMIT_CPU_1s | 1004.286 | rc=-9 |
| cpython_RLIMIT_FSIZE_1MB | 42.613 | rc=1 |
| monty_feed_time_200ms | 203.567 | TimeoutError: feed time limit exceeded: 200.040701ms > 200ms |
| monty_memory_soft_10MB | 3.735 | MemoryError: memory limit exceeded: 1600043462 bytes > 10000000 bytes |
| monty_no_memory_limit_1TB | — | skipped: unbounded allocation; pass --allow-unbounded-allocation only inside an external memory cgroup |
| monty_no_vm_limit_pool_request_timeout | 201.864 | monty worker killed after exceeding request timeout of 200ms |
| monty_recursion_100 | 4.235 | RecursionError: maximum recursion depth exceeded |
| monty_sleep_budget | 3.900 | TimeoutError: sleep limit exceeded: 5s > 100ms |
| monty_sleep_not_charged_to_feed | 304.240 | returned normally; system sleep is outside the feed budget |
| monty_string_prealloc_10MB | 3.321 | MemoryError: memory limit exceeded: 1000043560 bytes > 10000000 bytes |
| monty_suspensions_5 | 5.274 | RuntimeError: suspension limit 5 exceeded |
| monty_turn_time_100ms | 104.827 | TimeoutError: turn time limit exceeded: 100.060085ms > 100ms |

## Capability probes

T2 is a partial match: host `/usr` is readable, and process creation/FFI remain allowed.

| Probe | Monty | CPython subprocess | CPython bwrap | CPython in-process (unsafe) |
|---|---|---|---|---|
| ctypes_libc | deny (MontyRuntimeError) | ALLOW `ctypes-ok` | ALLOW `ctypes-ok` | ALLOW `ctypes-ok` |
| list_root | deny (MontyRuntimeError) | ALLOW `entries 28` | ALLOW `entries 7` | ALLOW `entries 28` |
| network_connect | deny (MontyRuntimeError) | ALLOW `connected` | deny (ConnectionRefusedError) | ALLOW `connected` |
| read_env | deny (MontyRuntimeError) | ALLOW `env-count 76` | ALLOW `env-count 3` | ALLOW `env-count 76` |
| read_host_file | deny (MontyRuntimeError) | ALLOW `read-ok` | deny (FileNotFoundError) | ALLOW `read-ok` |
| read_usr_file | deny (MontyRuntimeError) | ALLOW `usr-read 7f454c46` | ALLOW `usr-read 7f454c46` | ALLOW `usr-read 7f454c46` |
| spawn_process | deny (MontyRuntimeError) | ALLOW `spawned` | ALLOW `spawned` | ALLOW `spawned` |
| write_tmp | deny (MontyRuntimeError) | ALLOW `wrote` | ALLOW `wrote` | ALLOW `wrote` |

