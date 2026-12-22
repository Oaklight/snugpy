# Monty vs SnugPy agent-sandbox benchmark

Minimal, reproducible benchmark for **agent tool execution**, not a general
Python benchmark. It compares Monty 1.7.0 with CPython 3.14.9 from SnugPy and
system CPython 3.14, across security/capability tiers.

Status: 已完成 (harness); 已验证 (local run on 2026-12-21, aggregate tables in
`results/summary.md`). Other hosts: 未验证. This benchmark is research tooling;
it does not make CPython in-process execution a sandbox.

## Security tiers measured

| Tier | Runtime | Boundary | Claim tested |
|---|---|---|---|
| T0 | CPython `exec` in the benchmark process | none | Performance floor only. **Not a sandbox.** |
| T1 | Monty `Monty()` pool + worker subprocess | Rust language sandbox + crash-isolated child | No ambient filesystem/network/env/process/FFI in the language; worker has the caller's OS authority if the language boundary fails. |
| T1b | Bare CPython subprocess with inherited env | process + UID only | Crash/OOM separation, but full filesystem/network/process authority. |
| T2 | CPython under `bwrap` (namespaces, empty env, read-only `/usr` and runtime, private tmpfs, empty net ns, caps dropped, `no_new_privs`) | kernel namespaces + mount policy | Partial match for Monty's no-ambient-authority default. Host `/usr` is still readable, and `execve`/FFI remain allowed inside the namespace. |
| T2-M | Monty worker under the same `bwrap` | language sandbox + kernel namespaces | Defense in depth; cost of adding an OS boundary to Monty. |
| T3/T4 | container/VM/remote service | kernel/hypervisor/network | Discussed in the research report; not measured by this harness. |

The `bwrap` wrappers in this directory are **research wrappers**. They do not
install a seccomp BPF profile, cgroup limits, Landlock rules, or a production
network policy. They are not capability-equivalent to Monty: `spawn_process`,
`ctypes_libc`, and reads of host `/usr` still succeed inside T2. A production
policy must decide whether to allow them.

T2 is skipped when `bwrap` is absent or when a test sandbox cannot be created
(for example, when unprivileged user namespaces are disabled).

## Prerequisites

- Linux x86-64, Python 3.14 for the driver (needs `pydantic-monty`).
- `pydantic-monty==1.7.0` in the driver venv. The metapackage pins the matching
  client and runtime wheels.
- An extracted SnugPy runtime (the tested artifact is
  `snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime.tar.xz`).
- `bwrap` 0.13+ for T2 tiers.
- Enough free disk/RAM for 16 workers; no GPU is used.

Example setup:

```bash
python3.14 -m venv /tmp/monty-lab/.venv
/tmp/monty-lab/.venv/bin/pip install -r requirements.txt
mkdir -p /tmp/snugpy-runtime
tar -xJf /path/to/snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime.tar.xz \
  -C /tmp/snugpy-runtime
```

## Run

```bash
cd benchmarks/monty_agent
/tmp/monty-lab/.venv/bin/python run_benchmark.py \
  --snugpy-python /tmp/snugpy-runtime/snugpy-cpython3.14.9-linux-x86_64-static-lean-runtime/bin/python3 \
  --system-python /usr/bin/python3.14 \
  --snugpy-archive /path/to/snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime.tar.xz \
  --output /tmp/monty-results/local-linux-x86_64.json \
  --rounds 15 \
  --density-counts 1,4,16 \
  --monty-bwrap-wrapper ./monty_bwrap_wrapper.sh
python3 summarize.py /tmp/monty-results/local-linux-x86_64.json \
  > results/summary.md
```

Quick smoke run:

```bash
/tmp/monty-lab/.venv/bin/python run_benchmark.py \
  --snugpy-python /path/to/snugpy/bin/python3 \
  --output /tmp/monty-results/quick.json --quick --skip-density
```

The runner copies `monty_bwrap_wrapper.sh` next to the `monty` binary in the
driver venv, because Monty spawns workers with an empty environment. The
wrapper resolves the binary relative to itself. An existing different
`monty-bwrap` is backed up first.

Raw JSON is written outside the repository in the example above and is
gitignored. It contains host paths, environment metadata, and process IDs. The
tracked `results/summary.md` contains aggregate, non-sensitive tables.

### Unbounded allocation probe

The `monty_no_memory_limit_1TB` case is **skipped by default**. It removes the
VM memory budget and can cause multi-GB allocation or host OOM pressure. To
include it, pass `--allow-unbounded-allocation` only inside an external memory
cgroup or equivalent hard limit:

```bash
systemd-run --user --scope -p MemoryMax=2G \
  /tmp/monty-lab/.venv/bin/python run_benchmark.py ... \
  --allow-unbounded-allocation
```

The original research run executed this probe without a cgroup. It is not part
of the verified default result set.

## OS-level sandbox prototype (experimental)

`sandbox/` is an **experimental research prototype**. It extends the T2
wrapper with a libseccomp blacklist (with non-native ABI kill and `clone`
namespace-flag filtering), delegated cgroup v2 memory/pids/CPU limits,
rlimits, a wall-clock supervisor, and kill cleanup. Requested seccomp and
cgroup layers fail closed when unavailable. It makes no secure-isolation
claim.

See [`sandbox/README.md`](sandbox/README.md) and
[`docs/research/SANDBOX_PROTOTYPE_20261221.md`](../../docs/research/SANDBOX_PROTOTYPE_20261221.md).
Local status on 2026-12-21: 34/34 tests and 13/13 probes passed on one host.
`make check` runs the tests through `tests/test_sandbox_prototype.py` and
skips them when bwrap, user namespaces, libseccomp, cgroup delegation, or the
runtime (`SNUGPY_HOME`) are missing. Other hosts and the security properties
listed in the report: 未验证.

## Workloads

| Workload | What it represents |
|---|---|
| `startup` | New sandbox cost: pool creation, warm checkout, fresh worker per checkout, CPython one-shot, persistent-worker spawn, `bwrap` variants, unsafe in-process floor. |
| `agent_session` | Ten stateful REPL turns (orders, function, comprehensions, `json`, f-string). Monty feeds vs a persistent CPython worker vs replayed one-shot programs. |
| `compute` | `fib(24)`, 2,000-row JSON round trip, 100k-row aggregation, regex, string parsing. Execution only; warm interpreters. Outputs are cross-checked across all three runtimes. |
| `tool_calls` | 100/1,000 host calls and echo payloads of 0/1 KiB/100 KiB/1 MiB. Measures serialization and RPC overhead. |
| `limits` | `max_memory`, pre-allocation rejection, feed/turn time, recursion, suspensions, sleep budgets; CPython `RLIMIT_AS`, `RLIMIT_CPU`, `RLIMIT_FSIZE`. The unbounded 1 TB case is opt-in. |
| `security` | Reads of a per-run host file, host `/usr`, environment size, loopback network, process spawn, ctypes, writes. Also records `/proc` status of workers (namespaces, seccomp, caps, env size, cgroup). No external network traffic is generated. |
| `density` | 1/4/16 held sessions: spawn time, sequential run time, RSS per worker. |
| `imports` | 40 stdlib/third-party modules, each in a fresh Monty session and fresh CPython process. |
| `import_startup` | Fresh-interpreter cost of `json`, `ssl`, `sqlite3`, `ctypes`, `asyncio`, `traceback`, `dataclasses`, `enum`, and `numpy`; Monty new-pool comparison. |
| `snapshot` | Monty session dump/restore size and latency. CPython has no equivalent in this harness. |

## Method and caveats

- All CPython subprocesses use `-s` so the caller's `~/.local` and editable
  installs do not dominate startup. Use the same flag when reproducing.
- `rounds` defaults to 15; the report uses medians and p95. One run per host is
  not enough for a performance claim; re-run on an idle host and pin CPUs for
  publication-quality numbers.
- Monty "warm checkout" reuses a worker. `monty_fresh_worker_per_checkout`
  sets `max_checkouts_per_worker=1`, which Monty recommends for mutually
  untrusted callers. These are different security/performance points.
- CPython replay re-runs blocks 1..n in a fresh process for turn n, because a
  bare subprocess has no persistent session. A persistent worker models what a
  CPython-based agent service would build.
- The CPython worker is deliberately small (~100 lines) and uses JSON over
  stdio. It is **not** a security boundary and is not tuned for throughput.
  Its host-call numbers are a baseline, not a production RPC ceiling.
- SnugPy `static-lean` is built with Clang `-Oz`, no PGO/LTO; the system
  CPython is Arch's `-O3 --enable-optimizations --with-lto`. Compute results
  include this build-flag difference. Compare SnugPy profiles for a
  like-for-like compiler study.
- RSS is read from `/proc/<pid>/status` after one trivial feed. It is a
  point-in-time measurement, not peak RSS. Monty's docs quote ~2 MB baseline;
  this harness measured ~9 MB on this host/version.
- Monty worker discovery is restricted to descendants of the benchmark
  process, so concurrent Monty jobs on the same host are not counted as ours.
- Probe paths are unique per run. The host-file probe uses a temporary file;
  the network probe connects to a loopback listener in the driver and makes no
  external connection. The write probe checks whether a host file appeared.
- The harness does not attempt sandbox escapes, fuzzing, or side-channel
  tests. Capability probes show reachable functionality, not exploitability.
- No GPU or remote host is needed. `rbh101` was not used for the SnugPy
  comparison because its glibc is 2.35 while SnugPy `static-lean` targets a
  2.36 baseline, and its system Python is 3.10 (the Monty Python client needs
  >=3.11). Running there is 未验证.
