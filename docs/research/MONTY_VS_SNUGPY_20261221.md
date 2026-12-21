# Monty vs SnugPy CPython 3.14 for agent tool execution

**Date:** 2026-12-21
**Branch/worktree:** `review/monty-20261221` (integrated into local `main`; no push)
**Status:** 已完成 for source review and local harness; 已验证 for the measurements below on the stated host and for the default benchmark suite; 未验证 for other hosts, container/VM tiers, C-extension workloads, the opt-in unbounded-allocation probe, and production-hardened seccomp/cgroup policies.

## Executive summary

1. **Monty is not a small CPython.** It is an independent Rust Python
   implementation: Ruff parser, Monty bytecode compiler, stack VM, native
   Rust standard-library modules, and a worker-pool protocol. SnugPy is pinned
   CPython 3.14.9 with deployment files removed. The two projects optimize
   different things.
2. **Monty's OSS local sandbox is a language-level capability boundary, not an
   OS sandbox.** Its documentation states: "There is no container, no seccomp
   filter and no virtual machine" (`docs/security/architecture.md:9`). The
   worker subprocess gives crash isolation. It runs with the caller's UID,
   namespaces, cgroups, and network unless an external sandbox is added.
   SnugPy's README likewise says it is not a security sandbox and recommends a
   container or VM. **A CPython `exec`, restricted builtins, or a bare
   subprocess is not a security boundary.**
3. **For short agent sessions, Monty's process model is the main advantage.**
   On the local host, a new Monty pool plus `1+1` took 2.54 ms median; a warm
   checkout took 0.43 ms; a fresh worker per checkout took 1.95 ms. SnugPy
   CPython one-shot took 11.61 ms, and one-shot under `bwrap` took 16.49 ms.
   Sixteen Monty workers spawned in 59.48 ms versus 455.86 ms for sixteen
   CPython workers, and used about 8.9 MiB versus 12.0 MiB RSS per worker.
4. **Warm per-turn latency is close; host-call serialization is not.** A
   ten-turn stateful session took 0.60 ms on a warm Monty worker and 0.53 ms
   on a warm SnugPy CPython worker. But 1,000 small host calls took 68.26 ms
   through Monty versus 21.79 ms through the minimal CPython JSON worker (and
   0.091 ms for an unsafe in-process call). For a 1 MiB echoed value, Monty was
   faster (3.40 ms versus 8.04 ms), so payload shape matters.
5. **Compute results are mixed and include build-flag effects.** Monty was
   slower than SnugPy CPython on `fib(24)` (10.02 vs 5.67 ms), 100k-row
   aggregation (27.32 vs 23.22 ms), and string parsing (4.59 vs 3.89 ms), but
   faster on the JSON round trip (2.75 vs 4.16 ms) and regex workload (1.18 vs
   1.52 ms). SnugPy `static-lean` uses `-Oz`; the system CPython uses
   `-O3 --enable-optimizations --with-lto`. This is not a pure VM comparison.
6. **Monty has real resource controls, but safe defaults are the caller's
   job.** `max_memory`, `max_feed_duration`, and `max_turn_duration` default to
   unlimited; local pools default `request_timeout` to no deadline. The
   measured 200 ms feed budget fired at 204 ms, and the 100 ms turn budget at
   105 ms. A 10 MB memory budget rejected an 800 MB list and a 1 GB string in
   about 3-4 ms. The no-limit 1 TB probe is now opt-in and was skipped in the
   verified run; the original unguarded run observed worker termination, but
   that is not a cgroup guarantee. CPython `RLIMIT_CPU` took about 1 s and
   killed the process; `RLIMIT_AS` raised `MemoryError`; neither is a
   per-session policy.
7. **Compatibility is usually the deciding constraint.** Monty has no C
   extension ABI and no `sys.path`/site-packages. `numpy`, `pandas`, `ssl`,
   `sqlite3`, `ctypes`, `enum`, `contextlib`, and others are unavailable
   unless the host supplies an explicit module/value. SnugPy runs CPython
   3.14.9 with the core standard library (`ssl`, `sqlite3`, `ctypes`, `json`,
   `asyncio`) and the C-extension ABI; `test`/`headless` keep the broad
   stdlib, while runtime variants trim UI/database modules and `micro`/`nano`
   also remove site-packages. SnugPy can load CPython 3.14 extensions
   installed at image-build time. If an agent needs the Python data stack,
   Monty OSS is not a drop-in replacement.
8. **Recommended direction:** keep SnugPy as the full-compatibility runtime,
   add a real OS-sandbox launcher and per-session supervisor, and treat Monty
   as an optional low-latency tier for small, stdlib-only, untrusted snippets.
   Compare tiers at equal capability and tenant-isolation strength, not by
   comparing a bare CPython process with a locked-down Monty configuration.

## Audit corrections in this integration

The original `research/monty-20261221` commit was reviewed before integration.
The following corrections are part of this branch:

- The original report's numbers did not all match its own raw JSON. This
  report now uses the verified rerun in `results/summary.md`.
- T2 is **not** capability-equivalent to Monty. It mounts host `/usr`
  read-only and still permits `execve` and FFI. The new `read_usr_file` probe
  makes that explicit.
- The import matrix has 40 modules: Monty imported 21, SnugPy imported all 36
  stdlib modules, and both failed the four third-party packages. The original
  "38 modules / 34 stdlib" wording was wrong.
- Raw JSON is host-specific and is gitignored. Only the aggregate summary is
  tracked. Probe output no longer records hostnames, directory names,
  environment variable names, or the host-file contents.
- The unbounded 1 TB allocation probe is skipped unless
  `--allow-unbounded-allocation` is set. It must run under an external memory
  cgroup. The original unguarded observation is not a verified default result.
- Worker discovery is restricted to the benchmark's descendants, probe files
  use unique temporary paths, the network probe uses a loopback listener, and
  archive/harness hashes are recorded.

## 1. Scope, sources, and method

### Sources

- Monty source: `https://github.com/pydantic/monty` at commit
  `275ef38d9a4db29d6f922edc629e25e57f897e95` (2026-12-20). The checkout's
  workspace version is `1.8.0-beta.2`; the PyPI packages measured are
  `pydantic-monty`, `pydantic-monty-client`, and `pydantic-monty-runtime`
  1.7.0.
- SnugPy: this repository plus the local release artifact
  `snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime.tar.xz`
  (CPython 3.14.9, Clang 23.1.6, `static-lean`).
- Benchmark: `benchmarks/monty_agent/`. The raw JSON is generated locally and
  gitignored; the tracked aggregate tables are in `results/summary.md`.

### Measurement host

Linux 6.18.68, glibc 2.44, Intel Core Ultra 7 155H, 22 logical CPUs, load
average 0.51/0.78/1.77 (1/5/15 minutes) at collection time. Driver Python
3.14.10. No GPU was used.
`rbh101` was not used: its glibc is 2.35, below SnugPy `static-lean`'s 2.36
baseline, and its system Python is 3.10 while the Monty Python client requires
>=3.11. That remote run is 未验证.

The harness uses medians and p95 over 15 rounds unless noted: replay and
fresh-import cases use 5 rounds, compute and host-call cases use 7. CPython is
started with `-s` so the caller's user-site packages and editable installs do
not dominate startup. The CPython worker is deliberately small and uses JSON
lines over stdio; it is a baseline, not a production RPC system.

### What was and was not tested

- Tested: startup, stateful agent turns, five compute programs, host-call
  serialization, resource-limit behavior, capability probes, worker density,
  import surface, and Monty session dumps.
- Not tested in the verified default run: the unbounded 1 TB allocation case
  (opt-in only), sandbox escapes, fuzzing, side channels, numpy/pandas on
  SnugPy (not installed in the runtime archive), CRIU, Docker/gVisor/
  Firecracker, remote sandbox services, and production seccomp/cgroup policy.
  These are 未验证.

## 2. Architecture comparison

| Dimension | Monty 1.7.0 | SnugPy 0.1.0 / CPython 3.14.9 |
|---|---|---|
| Language implementation | Independent Rust VM. Ruff parser (`crates/monty/src/parse.rs`), Monty bytecode compiler and interpreter (`crates/monty/src/bytecode/`). No CPython code in the execution path. | CPython 3.14.9, built with `static-lean`; semantics and C-extension ABI are CPython's. |
| Target semantics | Documented as matching CPython 3.15 where implemented; many deliberate divergences. The PyPI README calls it a Python 3.15 sandbox. | Exact CPython 3.14.9 behavior for the enabled standard library and extensions. |
| Host integration | PyO3 client (`pydantic_monty._monty`) starts and drives workers. Host functions, host objects, `external_modules`, OS callbacks, and mounts are the only host-access mechanisms. | Normal Python: direct syscalls, sockets, `subprocess`, `ctypes`, imports, and C extensions. Any host interface is the application's responsibility. |
| Process model | `monty-pool` spawns `monty subprocess` workers over framed stdio. One checkout dedicates a worker to a session; reset between sessions. Defaults: `min_processes=1`, `max_processes=available_parallelism`, recycle after 1,000 checkouts (`crates/monty-pool/src/lib.rs:79-220`). | One OS process per interpreter invocation unless the application embeds CPython or builds a worker. No pool or session supervisor is shipped. |
| Spawn mechanics | `Command::new(binary).arg("subprocess").env_clear().stdin(piped).stdout(piped).kill_on_drop(true)` (`crates/monty-pool/src/worker.rs:150-180`). No `pre_exec`, rlimit, namespace, cgroup, seccomp, chroot, or uid/gid setup in that path. stderr is inherited. | `subprocess`/`fork`/`exec` or container runtime. SnugPy ships a scratch image with `USER 65532:65532` and no shell, but no per-task policy. |
| Session state | Persistent `MontyRepl`: heap, globals, intern table, source map, module cache, and feed counter persist across feeds. `Reset` drops session state. | Persistent process globals if the application builds a worker; otherwise fresh interpreter per process. |
| Serialization | Protobuf `monty.v1.Arena`: flat post-order node arena, shared sub-objects sent once, borrowed encoding, fallible decode with per-frame budget. 256 MiB frame cap; default 1 GiB decode budget (`crates/monty-proto/README.md`, `crates/monty-proto/src/frame.rs:26-33`). | Application-defined. The benchmark uses JSON lines. Native CPython objects need no serialization in-process; IPC can use pickle, JSON, Arrow, shared memory, etc. |
| Filesystem | No filesystem in the VM. `open`/`pathlib` suspend to host. `MountDir` uses `cap_std::fs::Dir` opened once and all operations relative to it (`crates/monty-fs/src/mount_table.rs:439`); overlay/read-only modes and virtual paths. | Full host filesystem subject to OS credentials and any container policy. |
| Network | No socket module or operation. Network must be a host function. | Full socket/SSL support. Network policy must come from netns, firewall, proxy, or container. |
| Imports | Built-in native modules plus vendored pure-Python CPython modules. Host modules are explicit mappings; files can be imported from mounts. No `sys.path`, site-packages, C extensions, or `__import__`. | CPython `sys.path` and C-extension ABI. `runtime`/`runtime-nano` keep preinstalled site-packages; `micro`/`nano` remove them; runtime variants remove pip/ensurepip. Install packages at image build. |
| Resource controls | VM checkpoints for memory/time/recursion/suspensions/sleep; `monty-alloc` hard allocator ceiling in the worker; pool wall/CPU supervisor. | OS mechanisms: rlimits, cgroup v2, `pids.max`, `cpuset`, `timeout`/pidfd. No per-feed or per-session accounting built in. |
| Crash isolation | Worker panic/abort is observed and replaced; session is lost. Python/JS APIs do not expose an in-process mode. | A crashing C extension can kill the worker process; with no process boundary it kills the host. |
| Snapshot/resume | Session dumps and mid-feed snapshots, typically small; restore in another worker. Unauthenticated format; caller must verify provenance. | No equivalent. `pickle` saves selected globals, not a paused call stack. CRIU is experimental/external. |
| Packaging | `pydantic-monty` metapackage (7,680 B), client wheel (4,832,967 B), runtime wheel (17,120,254 B). Installed worker binary 36,355,056 B. manylinux/musllinux/macOS/Windows wheels; CPython 3.11-3.15 clients. | Local `runtime` archive 6,557,188 B and 47,476,638 B extracted. CI `runtime` archive 6,563,328 B / 49,003,968 B installed; `runtime-nano` 3,724,212 B / 17,245,087 B (repository `results/summary.csv`). README reports a 31.95 MiB scratch image. Release only linux-x86_64; other targets CI-only. |

### 2.1 Monty's actual isolation boundary

The language VM has no operation that reads a file, opens a socket, reads the
environment, spawns a process, or calls native code. Those operations suspend
to the host. Mounts are capability-based (`cap-std`) rather than string-prefix
checks, and the worker protocol treats worker frames as untrusted, with a
decode budget before allocation.

The worker subprocess is still a normal Linux process. The source review and
`/proc` inspection agree:

- same UID/GID 1000 as the caller;
- same PID, mount, network, user, UTS, IPC, and cgroup namespaces as the
  caller;
- `NoNewPrivs: 0`, `Seccomp: 0`, no effective capabilities;
- empty environment (0 bytes), inherited cwd;
- no rlimits for address space or CPU, inherited cgroup;
- 16 MiB worker thread stack (`crates/monty-runtime/src/subprocess.rs:34`),
  reserved rather than committed.

The verified rerun recorded the same namespace IDs for the Monty worker and
the benchmark process, with `NoNewPrivs: 0` and `Seccomp: 0`. The `bwrap`
workers had distinct user/pid/net/mnt/ipc/uts/cgroup namespaces,
`NoNewPrivs: 1`, and `Seccomp: 0`.

Therefore the worker protects the host from **crashes and allocator aborts**,
not from a sandbox escape. Monty's own threat model says an escape gives the
attacker the worker process with the application's OS privileges, and
recommends the subprocess pool (rather than the in-process Rust crate) for
production. For hostile multi-tenancy, the worker should itself be placed in a
container/VM or the kind of namespace/seccomp/cgroup sandbox measured here as
T2-M.

### 2.2 SnugPy's actual isolation boundary

SnugPy removes files and changes build flags; it does not remove CPython's
syscall surface. A SnugPy process can read host files and environment,
connect to the network, spawn children, and call libc through `ctypes`. The
benchmark confirmed all of these in both bare-subprocess and unsafe
in-process modes.

The shipped scratch image improves deployment isolation (non-root UID, no
shell, read-only-friendly layout), but it does not create a per-task policy.
Running `docker run` with default settings still leaves the container's
network, writable layer, and process creation available to code. Per-task
isolation must be built with namespaces/seccomp/cgroups or a VM.

`static-lean` is also non-PIE (`configs/profiles.toml`), which reduces ASLR
coverage for the executable. That is a size/startup tradeoff, not a sandbox.
Hardened builds should be evaluated separately from size-optimized builds.

## 3. Actual constraints that matter for agents

### 3.1 Resource limits: precise but opt-in and cooperative

Defaults in `crates/monty-types/src/resource.rs:238-249`:

| Control | Default | Notes |
|---|---|---|
| `max_memory` | unlimited | Counts live bytes requested through the worker allocator, including compiled code and type checking. Excludes thread stacks, host conversion, mount memory, and some parser stack. |
| `max_feed_duration` | unlimited | Execution clock per feed; paused while suspended to host; resets each feed. Initial parse/compile is not charged. |
| `max_turn_duration` | unlimited | Execution clock between host round trips; resets each turn. |
| `max_recursion_depth` | 1000 | Catchable `RecursionError`; cannot be disabled. |
| `max_suspensions` | 1000 | Host calls/OS calls/name lookups; enforced by the host; cannot be disabled. |
| `max_total_sleep` | unlimited | Separate from execution time. System sleeps default to a 10 s per-sleep cap but do not consume feed/turn budget. |
| `request_timeout` | none for local pools | Wall-clock backstop per protocol turn; without it, a wedged worker is only bounded by configured VM limits or external mechanisms. |
| worker recycling | 1000 checkouts | Set to 1 for mutually untrusted callers; otherwise a compromised worker can serve later sessions. |

Other constraints from `docs/resource-limits.md` and the source:

- Checks are cooperative at interpreter checkpoints. Native operations may
  overrun; the pool can kill the worker after a grace period. After a memory
  or time limit fires, the session must be discarded.
- `monty-alloc` enforces a hard allocator ceiling by exiting the process
  (`crates/monty-alloc/src/lib.rs`). This is a worker-level backstop, not a
  host cgroup. Host memory can still be exhausted by worker baseline,
  non-allocator memory, host callbacks, and many workers.
- CPU-mode execution clocks are Linux-only and read `/proc/<pid>/stat` with
  PID-reuse protection (`crates/monty-pool/src/cpu_clock.rs`). The supervisor
  polls every 5 ms (`crates/monty-pool/src/cpu.rs:9`).
- There is no session-lifetime execution budget. A loop across many feeds or
  many quick host calls must be bounded by host accounting, `max_feed_duration`,
  `max_suspensions`, and an external deadline.
- `max_memory` does not cover host-side memory. `MemoryFile` content,
  `CollectString`, host objects, and mount state have separate caps.

Measured consequences:

| Case | Result |
|---|---|
| 10 MB budget, `[0] * 100_000_000` | `MemoryError` in 3.73 ms, before allocation. |
| 10 MB budget, `'a' * 10**9` | `MemoryError` in 3.32 ms, before allocation. |
| No memory budget, `'a' * 10**12` | Skipped in the verified run. The original unguarded run observed worker termination in 3.63 ms; this is worker-allocator behavior, not a cgroup guarantee. The case now requires `--allow-unbounded-allocation`. |
| 200 ms feed budget, `while True` | `TimeoutError` at 203.57 ms (about 4 ms over). |
| 100 ms turn budget, `while True` | `TimeoutError` at 104.83 ms. |
| No VM time limit, pool `request_timeout=200ms` | Worker killed at 201.86 ms with `MontyCrashedError`. |
| 100 ms feed budget, `sleep(0.3)` | Returned normally after 304.24 ms: sleep is not execution time. Use `max_total_sleep` and a wall deadline. |
| CPython `RLIMIT_AS=64MB` | `MemoryError`; 37.75 ms including process startup. |
| CPython `RLIMIT_CPU=1s` | SIGKILL at about 1003 ms; integer-second, per-process, not per-session. |
| CPython `RLIMIT_FSIZE=1MB` | `EFBIG`; works only for file-size writes, not memory/CPU/network. |

### 3.2 Python semantics and imports

Monty implements enough Python for code-mode agents, not full Python:

- Supported: functions/closures/lambdas, generators, classes with Python-only
  bases, dataclasses subset, comprehensions, pattern matching, f-strings,
  `async`/`await` subset, many stdlib modules, native `pydantic` subset.
- Rejected at parse time: async generators, `async with`, `async for`,
  `try*`/`except*`, PEP 695 `type` aliases, t-strings.
- Missing: `compile`, `globals`, `vars`, `dir`, `__import__`, user-defined
  exception classes, subclassing built-in types/exceptions, `memoryview`,
  `input`, `breakpoint`, and many modules (`enum`, `contextlib`, `struct`,
  `inspect`, `logging`, `traceback`, `uuid`, `urllib`, `socket`, `subprocess`,
  `threading`, `ctypes`, etc.).
- Divergences: `enumerate`, `zip`, and `reversed` are eager; `re` uses Rust
  `fancy-regex`; only selected dunders are dispatched; `assert` messages
  differ; no module object; only UTF-8/ASCII/Latin-1/UTF-16/UTF-32 codecs.
- Type checking is optional, powered by `ty`; prewarming costs about 6 MiB
  per worker and can reject unsupported APIs before execution.
- Version skew: the measured PyPI 1.7.0 worker does not import `pydantic`.
  The source checkout at `1.8.0-beta.2` contains a native `pydantic` module
  (`crates/monty/src/modules/pydantic/`). Source-main capabilities are noted
  where they differ from the measured wheel.

The import probe confirmed the practical split. Monty imported 21 of the 40
probed modules; SnugPy imported all 36 stdlib modules in the list. Both failed
`numpy`, `pandas`, `pydantic`, and `requests` in the tested installations
(SnugPy because the runtime archive has no preinstalled packages; Monty
because it has no site-packages). SnugPy's `runtime` variant is designed to
keep packages installed at image build time, but a numpy-on-SnugPy benchmark
is 未验证 here. Each import now runs in a fresh Monty session and a fresh
CPython process.

Fresh-process import cost matters for per-task CPython: `import json` took
18.03 ms end-to-end, `traceback` 36.15 ms, and `asyncio` 65.60 ms, versus
11.61 ms for a bare interpreter. Monty's new-pool import cost stayed around
2.6-3.9 ms because its modules are compiled into the worker.

### 3.3 Determinism

Monty offers a fixed clock (`os_policy['datetime']`), configurable timezone,
`process_time='zero'` default, seeded `random`, and no ambient environment.
These are useful for reproducible agent runs. In a probe, two runs with a
fixed clock and `random.seed(7)` returned the same timestamp and random value.

Neither runtime is deterministic by default: Monty reads the wall clock and
seeds `random` from OS entropy unless configured; CPython also has time,
`random`, and hash randomization. Monty's resource-limit checks are more
explicit, but host callbacks and wall-clock scheduling remain nondeterministic.
For CPython, set `PYTHONHASHSEED`, seeds, clock/time policy, and input ordering
explicitly; for Monty, use fixed `os_policy` and `RandomStart::Seed`.

### 3.4 Snapshots

Monty can serialize an idle session or a suspended call stack. The measured
idle dump was 1,185 bytes, `dump()` took 0.10 ms, and restore plus a feed took
0.31 ms. This is a real differentiator for human-in-the-loop and forking
agent state.

The security caveat is equally important: snapshots are unauthenticated and
not fully validated. Invalid bytes may produce incorrect results, panic, or
hang. A restored snapshot can request host callbacks under the restoring
checkout's policy. Treat snapshots as trusted, integrity-protected data, not
as a safe interchange format for untrusted input.

## 4. Measured results

Full tables are in `benchmarks/monty_agent/results/summary.md`. Key numbers
below are medians.

### 4.1 Startup and per-task interpreter cost

| Tier | Median ms | Interpretation |
|---|---:|---|
| Monty new pool + checkout + `1+1` | 2.54 | Worker spawn and protocol setup. |
| Monty warm checkout + `1+1` | 0.43 | Reuses a worker; not a fresh OS process. |
| Monty `max_checkouts_per_worker=1` | 1.95 | Fresh worker per task, the setting for mutually untrusted callers. |
| Monty worker in `bwrap`, new pool | 8.78 | Adds namespace/mount setup. |
| Monty worker in `bwrap`, warm checkout | 0.61 | Warm path remains cheap. |
| SnugPy CPython `-s -c '1+1'` | 11.61 | Fresh interpreter per task. |
| SnugPy CPython one-shot in `bwrap` | 16.49 | T2 partial capability match. |
| SnugPy persistent worker spawn + first turn | 36.91 | Includes worker imports and protocol setup. |
| SnugPy persistent worker in `bwrap` + first turn | 44.37 | T2 with a persistent session. |
| CPython in-process `exec` (unsafe) | 0.015 | Performance floor only; no isolation. |

Monty's published 0.80 ms new-sandbox and 5 ms new-pool figures were measured
on an Apple M3 Max with a different version and idle pattern. The local
results are the same order of magnitude, not a reproduction of those exact
numbers.

### 4.2 Ten-turn agent session

| Tier | Median ms |
|---|---:|
| Monty warm session (10 feeds) | 0.60 |
| SnugPy CPython warm worker (10 execs) | 0.53 |
| CPython in-process `exec` (unsafe) | 0.15 |
| SnugPy CPython worker in `bwrap`, warm | 0.71 |
| Monty new pool + 10 feeds | 2.98 |
| SnugPy CPython worker spawn + 10 execs | 41.10 |
| SnugPy CPython `bwrap` worker spawn + 10 execs | 44.33 |
| SnugPy CPython one-shot replay | 139.92 |
| SnugPy CPython `bwrap` replay | 179.13 |

The replay rows matter because a bare one-shot process has no session: turn
*n* must re-run turns 1..*n*. A persistent CPython worker avoids that, which
is why a production CPython agent service should not be modeled as
`python -c` per turn. But even a warm CPython worker does not provide a
sandbox by itself; it must be wrapped in T2/T3 policy.

### 4.3 Compute

| Workload | Monty ms | SnugPy CPython ms | System CPython ms |
|---|---:|---:|---:|
| `fib(24)` | 10.02 | 5.67 | 3.51 |
| JSON round trip, 2,000 rows | 2.75 | 4.16 | 2.67 |
| 100k-row aggregation | 27.32 | 23.22 | 15.69 |
| Regex, ~40 KB text | 1.18 | 1.52 | 1.30 |
| String parse, 5,000 records | 4.59 | 3.89 | 2.56 |

All outputs matched between Monty and both CPython builds. The system CPython
is Arch's `-O3 --enable-optimizations --with-lto`; SnugPy `static-lean` is
`-Oz` without PGO/LTO; neither had JIT enabled
(`sys._jit.is_available() == False`). The recorded `CONFIG_ARGS` confirm the
flags. The SnugPy-vs-system gap is therefore partly a compiler-profile result.
A future benchmark should run the same workloads on SnugPy `baseline`, `lto`,
and `static-lean` profiles, with CPU pinning and repeated runs.

### 4.4 Host calls and serialization

| Case | Monty ms | CPython JSON worker ms | Unsafe in-process ms |
|---|---:|---:|---:|
| 100 `host_add` calls | 7.06 | 2.35 | 0.022 |
| 1,000 `host_add` calls | 68.26 | 21.79 | 0.091 |
| Echo 0 bytes | 0.21 | 0.15 | — |
| Echo 1 KiB | 0.46 | 0.14 | — |
| Echo 100 KiB | 1.03 | 0.96 | — |
| Echo 1 MiB | 3.40 | 8.04 | — |

Monty pays for a cross-process suspend, protobuf arena encode/decode, PyO3
conversion, and the host callback. The CPython worker pays for a pipe and
JSON. Small calls are about 3.1x more expensive through Monty; the 1 MiB echo
reverses the order. One plausible explanation is that the arena avoids
repeated JSON string copies, but that is an inference until profiled. A
production benchmark should test nested objects, shared references, bytes,
exceptions, and batched tool calls, not only scalars.

### 4.5 Density

| Workers | Monty spawn total ms | Monty run total ms | Monty KiB/worker | CPython spawn total ms | CPython run total ms | CPython KiB/worker |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 0.67 | 2.66 | 9,076 | 29.57 | 0.14 | 12,248 |
| 4 | 2.18 | 3.56 | 9,006 | 117.23 | 1.50 | 12,237 |
| 16 | 59.48 | 7.57 | 9,157 | 455.86 | 5.41 | 12,250 |

Monty's worker-per-session model scales much better for cold fan-out. The
run-total row is one trivial feed per held session, executed sequentially;
CPython is faster there. RSS is point-in-time after one feed, not peak.
Monty's docs quote roughly 2 MB baseline; this host/version measured about
9 MB. A production capacity model must add `max_memory` headroom, thread
stacks, host conversion, and concurrent protocol buffers.

## 5. Matched security/capability tiers

Comparing a bare CPython process to Monty is not a security comparison. The
benchmark uses these tiers:

| Tier | Isolation | Capabilities | Use |
|---|---|---|---|
| T0 | None (in-process `exec`) | Full host | Performance floor only; must never be called a sandbox. |
| T1-M | Monty language sandbox + worker process | No ambient FS/env/net/process/FFI; host-granted capabilities only | Low-latency untrusted snippets, accepting the worker's OS authority as the escape impact. |
| T1-C | Bare CPython subprocess, inherited env | Full host FS/net/process at caller's UID | Crash/OOM isolation only. |
| T2-C | CPython in `bwrap`: user/pid/net/mnt/ipc/uts/cgroup namespaces, empty env, read-only host `/usr` and runtime, private tmpfs, caps dropped, `no_new_privs` | No host `/etc`, `/home`, or `/tmp`; no network; process creation and FFI still allowed; host `/usr` readable | Partial capability match for Monty's no-ambient-authority posture. Not security-equivalent. |
| T2-M | Monty worker inside the same `bwrap` | Language sandbox + kernel boundary | Defense in depth and the fair comparison when SnugPy is given a kernel sandbox. |
| T3 | Container with seccomp/AppArmor, cgroup v2, network policy, read-only rootfs, non-root UID | Explicit per-task policy | Production baseline for CPython; not measured here. |
| T4 | gVisor/Kata/Firecracker or a remote sandbox service | Kernel/hypervisor or remote trust boundary | Higher isolation and/or off-host execution; not measured here. |

The T2 wrappers in this repository are intentionally minimal. They do not
install a seccomp BPF filter, AppArmor profile, Landlock rules, or cgroup
limits. `bwrap` shows `NoNewPrivs: 1` and distinct namespaces, but `Seccomp:
0`. The probes show why the distinction matters: `read_usr_file`,
`spawn_process`, and `ctypes_libc` succeed inside T2. Host `/usr` is mounted
read-only, and process creation and FFI exist inside the namespace. T2 is
therefore a partial match for filesystem/network/environment isolation, not a
matched security boundary. A production policy must decide which of those
capabilities to deny with seccomp, mount policy, or a VM.

A fair comparison must hold these fixed across tiers:

1. **Tenant model:** same-process, same-worker reuse, fresh process per task,
   or fresh VM per task. Monty's default 1,000-checkout reuse is not equivalent
   to a fresh CPython process per task.
2. **Capabilities:** mount set, writable paths, network egress, env vars,
   host RPC surface, entropy/clock, and whether `execve`/FFI are allowed.
3. **Budgets:** memory (RSS vs allocator bytes), CPU time vs wall time,
   process count, file-write bytes, network bytes, and host-call count.
4. **Failure semantics:** what happens on limit hit (catchable exception,
   process death, session loss), and whether the host stays healthy.
5. **State:** cold vs warm, persistent session vs replay, and snapshot trust.

## 6. Proposed full benchmark

### 6.1 Representative agent workloads

The minimal harness covers code-mode mechanics. A full benchmark should add:

1. **Tool orchestration:** 10-100 tool calls per task with realistic argument
   and result sizes, including nested objects, bytes, exceptions, and
   parallel/batched calls. Measure host-call overhead separately from tool
   execution.
2. **Data analysis:** CSV/JSON parsing, `statistics`, `datetime`, regex, and
   `sqlite3` on 1-100 MB inputs. Run a numpy/pandas variant only on runtimes
   that can install them (SnugPy `runtime`), with the same package versions.
3. **File-transform tasks:** read N files from a read-only mount, write a
   report to a writable/overlay mount, and verify host-side effects. Include
   symlink and `..` escape probes for the mount boundary.
4. **Long-lived sessions:** 100-1,000 turns with growing state; measure
   per-turn latency drift, memory growth, GC behavior, worker recycling, and
   session-dump size.
5. **Human-in-the-loop:** suspend at a tool call, dump, wait, restore in a
   fresh process, and resume. Measure dump size, restore latency, and
   correctness across versions.
6. **Adversarial limits:** infinite loops, deep recursion, huge strings and
   containers, many host calls, sleeping loops, compile-bombs, deep nesting,
   large `repr`, and decompression/JSON bombs. Measure detection latency,
   overshoot, host survival, and whether the session is correctly discarded.
7. **Cold fan-out:** 100-1,000 concurrent tasks with a realistic arrival
   process. Measure p95/p99 start latency, spawn throughput, memory per
   tenant, failure/retry rate, and cost per 1,000 sessions.
8. **Import-heavy tasks:** cold stdlib imports and third-party imports; compare
   SnugPy `runtime` (with `__pycache__`) and `runtime-nano` (without).
9. **Determinism:** repeated runs with fixed seeds/clocks; compare output
   hashes and resource-limit decisions across runs and worker reuse counts.

### 6.2 Metrics

- Latency: p50/p95/p99 for new session, first turn, subsequent turns, host
  call, snapshot, and limit detection.
- Throughput: sessions/s, turns/s, host calls/s, MB/s across the boundary,
  and spawn/s.
- CPU: user+system CPU per task, CPU overhead of isolation, and CPU-time
  budget accuracy (Linux `cpu.stat`/process CPU clocks).
- Memory: baseline RSS, marginal RSS per session, peak RSS, cgroup
  `memory.peak`, allocator bytes vs RSS, and OOM/kill counts.
- Serialization: bytes on the wire, encode/decode CPU, size amplification,
  and zero-copy behavior for bytes/strings.
- Limits: configured budget, actual consumption at termination, overshoot,
  time to detect, and host health after the event.
- Security: capability matrix, namespace/seccomp/cgroup/LSM state, mount
  escape probes, and cross-session residue tests.
- Compatibility: workload pass rate, unsupported-feature list, and CPython
  divergence count. Report failures, not only successes.
- Deployment: download bytes, installed bytes, image bytes, cold-pull time,
  supported OS/arch/Python matrix, and native dependency requirements.
- Economics: sessions per GiB, sessions per core, and estimated cost per
  1,000 agent tasks at a fixed latency SLO.

### 6.3 Methodology requirements

- Pin runtime, worker, client, kernel, and compiler versions. Record the
  exact artifact hashes.
- Separate cold start, warm session, and fresh-process-per-task modes.
- Pin CPUs and isolate the benchmark cgroup; run on an idle host. Report
  load average and CPU frequency governor. Repeat on at least two machines.
- Use the same capability manifest for every tier. Publish the manifest
  next to the results.
- Report medians and tail percentiles over enough samples; include raw JSON.
- For CPython build comparisons, hold compiler flags constant or test
  multiple SnugPy profiles. Do not attribute `-Oz` vs `-O3` differences to
  the VM alone.
- For security claims, use adversarial tests in addition to functional
  probes; do not infer security from the absence of a `socket` module.

### 6.4 Feasibility

- **Feasible now:** T0/T1/T2 tiers, the workloads above, cgroup v2
  `memory.max`/`cpu.max`/`pids.max`, `systemd-run --user --scope`, and
  `bwrap` with a generated seccomp profile. All run on the local host.
- **Needs more engineering:** a production SnugPy supervisor with per-session
  cgroups, pidfd cleanup, seccomp user notification for policy decisions,
  mount/overlay lifecycle, and a stable tool RPC protocol.
- **Needs infrastructure/credentials:** Docker/containerd with a hardened
  profile, gVisor/Kata/Firecracker, and Daytona/E2B/Modal/Logfire Agent
  Sandboxes. These are 未验证 here.
- **rbh101:** usable only after providing a glibc >=2.36 userland (container
  or conda sysroot) and Python >=3.11 for the Monty client. Do not run on the
  GPU nodes without CPU/memory isolation; no GPU work is needed.

## 7. Engineering roadmap for SnugPy

| Priority | Work item | Deliverable / acceptance criterion |
|---|---|---|
| P0 | Publish a threat model and tier names | State explicitly that in-process `exec`, restricted builtins, and a bare subprocess are not sandboxes. Define T1-C/T1-M/T2/T3 capability manifests and tenant models. |
| P0 | Add this benchmark to CI as a manual job | Reproduce startup, agent-session, limit, import, and capability tables on a pinned runner; upload raw JSON. No performance regression gate until variance is understood. |
| P1 | `snugpy sandbox` launcher | One command that creates user/pid/net/mnt/ipc/uts/cgroup namespaces, `no_new_privs`, dropped caps, read-only runtime bind, tmpfs, empty env, optional network proxy, and an explicit mount manifest. Acceptance: the capability probes in this harness pass/deny exactly as the manifest declares. |
| P1 | cgroup v2 + pidfd supervisor | Per-session `memory.max`, `memory.high`, `cpu.max`, `pids.max`, `cpuset.cpus`, and `cgroup.kill`; pidfd-based cleanup; no orphaned workers after client death. Acceptance: infinite loop/1 TB allocation cannot affect a sibling session or the host. |
| P1 | Seccomp and LSM policy | Default-deny profile for `socket`, `execve`, `fork`/`clone3` (as policy dictates), `ptrace`, `bpf`, `mount`, `keyctl`, and module syscalls; AppArmor/SELinux/Landlock where available. Acceptance: profile is versioned, testable, and documented as a compatibility tradeoff. |
| P1 | Persistent CPython session worker | Framed RPC over stdio/Unix socket with host tool calls, stdout/stderr streaming, cancellation, per-session state, and no ambient host authority beyond the sandbox. Acceptance: warm ten-turn session stays within 2x of the minimal worker measured here while running under T2. |
| P1 | Fresh-worker and reuse modes | `--workers=per-task` for mutually untrusted tenants, and `--workers=pool --max-checkouts=N` for trusted reuse. Document that pool reuse is a cross-session trust decision. |
| P2 | Monty fast-path adapter | Route small, stdlib-only, no-mount snippets to Monty when its capability set matches the manifest; fall back to SnugPy for full compatibility. Acceptance: one API, explicit policy, and no silent semantic fallback. |
| P2 | SnugPy profile performance matrix | Run `baseline`, `size`, `lto`, `static`, and `static-lean` on the compute suite with CPU pinning; decide whether a `-O2`/`-O3` runtime profile is worth the size cost for agent workloads. |
| P2 | Hardened build variant | Evaluate PIE, full RELRO, stack protector, `_FORTIFY_SOURCE`, and CET where supported. Publish size/startup/security deltas; do not silently change `static-lean`. |
| P2 | Snapshot/restore research | Evaluate Monty-style session dumps for CPython globals (supported types only) and CRIU for whole-process checkpoints. Treat CRIU as experimental and snapshots as trusted input. |
| P3 | Remote/VM adapters | Add T4 adapters (E2B/Daytona/Modal/Logfire Agent Sandboxes or an internal Firecracker/gVisor pool) behind the same capability manifest. |
| P3 | Supply-chain and release gates | SBOM, provenance attestation, signed worker/runtime artifacts, and a pinned-binary policy for Monty workers (`binary_path`, not `PATH`). |

## 8. Bottom line

Monty and SnugPy solve different problems. Monty is a **low-latency capability
sandbox with a deliberately small Python**. SnugPy is **full CPython with a
small deployment footprint and no built-in sandbox**.

For agent tool execution:

- Choose Monty when the code is short, stdlib-only, and the host can expose
  every needed capability as a validated function or mount. Add a kernel/VM
  boundary when worker compromise is in scope.
- Choose SnugPy when compatibility, C extensions, or existing packages are
  required. Put it behind a real T2/T3/T4 boundary; do not describe an
  in-process interpreter or bare subprocess as secure.
- The most useful engineering work for SnugPy is not reimplementing Python.
  It is a small, auditable sandbox launcher, a per-session cgroup/pidfd
  supervisor, and a benchmark that compares equal isolation and capability
  tiers. Monty is a useful optional fast path, not a replacement for CPython.

## Appendix A: Reproduce

See `benchmarks/monty_agent/README.md`. The verified local command was:

```bash
cd benchmarks/monty_agent
/tmp/monty-lab/.venv/bin/python run_benchmark.py \
  --snugpy-python /tmp/snugpy-runtime/snugpy-cpython3.14.9-linux-x86_64-static-lean-runtime/bin/python3 \
  --system-python /usr/bin/python3.14 \
  --snugpy-archive /home/pding/projects/snugpy/dist/snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime.tar.xz \
  --output /tmp/monty-review-final.json \
  --rounds 15 \
  --density-counts 1,4,16 \
  --monty-bwrap-wrapper ./monty_bwrap_wrapper.sh
python3 summarize.py /tmp/monty-review-final.json > results/summary.md
```

The raw JSON is intentionally not committed. It contains host paths, process
IDs, and namespace/cgroup metadata. `results/summary.md` is the tracked
aggregate. The benchmark also records SHA-256 hashes of the harness files, the
Monty worker binary, and any `--snugpy-archive` supplied.

## Appendix B: Key source references

- Monty security model: `docs/security/architecture.md`,
  `docs/security/threat-model.md`.
- Monty resource limits: `docs/resource-limits.md`,
  `crates/monty-types/src/resource.rs`, `crates/monty-alloc/src/lib.rs`,
  `crates/monty-pool/src/cpu.rs`, `crates/monty-pool/src/cpu_clock.rs`.
- Monty worker spawn: `crates/monty-pool/src/worker.rs:150-180`; pool
  defaults: `crates/monty-pool/src/lib.rs:79-220`.
- Monty protocol: `crates/monty-proto/README.md`,
  `crates/monty-proto/src/frame.rs`, `crates/monty-proto/src/decode_budget.rs`.
- Monty filesystem: `crates/monty-fs/src/mount_table.rs`,
  `crates/monty-fs/src/path_security.rs`, `docs/filesystem.md`.
- Monty semantics: `docs/limitations/index.md` and per-module pages.
- Monty snapshots: `docs/snapshots.md`.
- SnugPy build/security claims: `README_en.md:122-124`,
  `configs/profiles.toml`, `configs/versions.toml`,
  `configs/distributions.toml`, `docker/runtime-scratch.Dockerfile`.

## Appendix C: Measured artifact hashes

| Artifact | SHA-256 |
|---|---|
| `snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime.tar.xz` | `7723096da2b36ff25f76b02075afcc6df2c25c3b18d9d4b84e31a18d208f9e64` |
| `pydantic_monty-1.7.0-py3-none-any.whl` | `e74fb9dc4f0b28dc600816ffc39a5aae5e67275b5b71152cb9e21a1dfd6e0665` |
| `pydantic_monty_client-1.7.0-cp314-cp314-manylinux_2_28_x86_64.whl` | `c50f30f292bbbb8370f5a511b89c8661d9a2956ad258ba7702ae33fd32e235fe` |
| `pydantic_monty_runtime-1.7.0-py3-none-manylinux_2_28_x86_64.whl` | `e7636925b62abb56d411ca49c9be243858e2725c70658d8bd8bd87414901024a` |
| Installed `monty` worker binary | `8b82cdca3d0caf1be04df071f4fa349e7d033cff83393cc7fc850ac2b59fd4ba` |
| Monty source commit | `275ef38d9a4db29d6f922edc629e25e57f897e95` |

The SnugPy archive measured here is the repository's local `dist/` artifact
(6,557,188 bytes). The repository's `results/summary.csv` records a CI-built
`runtime` archive of 6,563,328 bytes and installed size of 49,003,968 bytes;
small differences reflect build paths, timestamps, and stripping. The
`runtime-nano` figures quoted in the report come from that CSV.
