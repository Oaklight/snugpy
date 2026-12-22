# SnugPy OS-level sandbox prototype (experimental)

> **Experimental research prototype.** It makes no secure-isolation claim.
> Do not use it to run untrusted code in production.

Minimal Linux launcher for one SnugPy CPython payload per sandbox. It combines
bubblewrap namespaces and mount policy, a libseccomp blacklist, cgroup v2 and
rlimits, a wall-clock supervisor, and kill cleanup.

Status: **已完成** for the prototype; **已验证** on one local host (Arch Linux,
kernel 6.18.68-2-lts, x86_64, bwrap 0.13.1, libseccomp 2.6.2, delegated
cgroup v2) on 2026-12-21. Other hosts,
kernels, and permission models: **未验证**. This is research tooling, not a
production sandbox. No secure-isolation claim is made.

## Files

| File | Purpose |
|---|---|
| `snugpy_sandbox.py` | Launcher, policy, feature detection, cgroup/seccomp setup, supervisor, CLI. |
| `test_sandbox.py` | 34 `unittest` tests: 6 host-independent unit tests and 28 escape/control/limit/cleanup tests. `tests/test_sandbox_prototype.py` runs them under `make check`. |
| `run_escape_probes.py` | Control-vs-sandbox probe runner. Writes structured JSON evidence. |

Raw probe JSON contains host paths and process IDs. It is written to
`/tmp/snugpy-sandbox-probes.json` by default and is not committed
(`results/` is gitignored).

The full analysis, including tested controls versus unverified kernel/security
guarantees, is in
[`docs/research/SANDBOX_PROTOTYPE_20261221.md`](../../../docs/research/SANDBOX_PROTOTYPE_20261221.md).

## Requirements

- Linux with unprivileged user namespaces. The launcher checks this with a
  real `bwrap --unshare-user` probe.
- `bwrap` 0.13+ (0.13.1 tested). Required.
- An extracted SnugPy runtime. Set `SNUGPY_HOME` or pass `--runtime`.
- `libseccomp.so.2` for the seccomp layer. Without it the launcher **fails
  closed**: it returns an error and does not start the payload. Pass
  `--no-seccomp` to run without the layer explicitly.
- A writable delegated cgroup v2 subtree with `memory` and `pids` in
  `cgroup.subtree_control` for the cgroup layer; `cpu` is used when
  delegated (check `cgroup.limits` in the result). Without delegation the
  launcher **fails closed**. Pass `--no-cgroup` to run with rlimits only;
  that mode has no pids limit.
- Python 3.10+ for the launcher. The payload uses the SnugPy runtime
  (CPython 3.14.9 in the tested artifact).

The launcher never writes `cgroup.subtree_control`, never installs a profile
on the host, and never needs root in the tested configuration.

## Quick start

```bash
cd benchmarks/monty_agent/sandbox
export SNUGPY_HOME=/tmp/snugpy-sandbox-runtime

# Host feature detection
python3 snugpy_sandbox.py --probe-features

# One-shot execution
python3 snugpy_sandbox.py -c 'print(1 + 1)'

# Full result, including cgroup accounting and cleanup
python3 snugpy_sandbox.py -c 'print(1 + 1)' --json

# A script, mounted read-only at /sandbox/task.py
python3 snugpy_sandbox.py --script /path/to/task.py

# Policy variants
python3 snugpy_sandbox.py -c 'import subprocess; subprocess.run(["/usr/bin/echo", "hi"])' --no-spawn
python3 snugpy_sandbox.py -c 'print("host network")' --network host
python3 snugpy_sandbox.py -c 'print("rlimits only")' --no-cgroup --no-seccomp
```

Exit status is the payload exit code, `124` on wall timeout, `128 + signal`
when the payload dies from a signal, and `2` for launcher errors. `--json`
prints the full result; `--output PATH` writes it to a file.

## Tests and probes

```bash
cd benchmarks/monty_agent/sandbox
export SNUGPY_HOME=/tmp/snugpy-sandbox-runtime

python3 -m unittest -v test_sandbox.py
python3 run_escape_probes.py --output /tmp/snugpy-sandbox-probes.json
```

Tests skip (they do not fail) when the runtime, bwrap, unprivileged user
namespaces, libseccomp, a delegated cgroup, or x86_64 is missing.

The tests use only local resources. They do not contact `rbh101`, external
addresses, or any remote service. Network probes use a loopback listener in
the test process and the TEST-NET address `192.0.2.1`; the empty network
namespace has no route. Resource-exhaustion probes run only inside the
sandbox and are bounded by cgroup memory/pids limits and the supervisor
timeout.

## Default policy

| Control | Default |
|---|---|
| Namespaces | user, PID, mount, IPC, UTS, cgroup, network (`--unshare-all`) |
| Network | `none`: empty netns, loopback down. `host` is an explicit non-isolated control. |
| Filesystem | read-only `/usr`, `/lib*`, SnugPy runtime; private tmpfs `/tmp`; minimal `/dev`; new `/proc`; no `/etc`, `/home`, `/root`, `/sys`, `/var`, `/run` |
| Environment | `PATH=/usr/bin:/bin`, `LC_ALL=C.UTF-8`, `PWD=/` only |
| Capabilities | all dropped; `no_new_privs`; nested user namespaces disabled |
| Seccomp | blacklist, default allow, `EPERM` for 55 dangerous syscalls on x86_64; `clone` with any `CLONE_NEW*` flag gets `EPERM`; `clone3` gets `ENOSYS` (libc falls back to `clone`); i386/x32 ABI syscalls kill the process |
| cgroup v2 | `memory.max=256 MiB`, `memory.swap.max=0`, `pids.max=64`, `cpu.max=50000 100000`, `memory.oom.group=1` |
| rlimits | `RLIMIT_AS=1 GiB`, `RLIMIT_CPU=2 s`, `RLIMIT_FSIZE=8 MiB`, `RLIMIT_NOFILE=64`, `RLIMIT_CORE=0` |
| Timeout | 5 s wall clock, then `cgroup.kill` and SIGKILL to bwrap's own process group |
| Output | 1 MiB per stream, then drained and discarded |

`--ro-bind PATH` widens the filesystem policy and is recorded in the result.
`--no-spawn` adds `clone`, `clone3`, `fork`, and `vfork` to the seccomp
blacklist. `execve` must remain allowed because bwrap execs the payload after
installing the filter; `--no-spawn` prevents creating new processes, not
replacing the current image.

## Known gaps

These are **未验证** or missing, not implied guarantees:

- The seccomp profile is a blacklist. It does not constrain `ioctl`, `prctl`,
  `seccomp`, `landlock_*`, or unknown/future syscalls. A whitelist profile is
  not implemented. Seccomp cannot inspect `clone3` flags, so `clone3` is
  denied completely; a runtime that needs `clone3` without fallback fails.
- No Landlock, AppArmor, SELinux, audit, or LSM policy.
- No network egress policy beyond `none` or `host`; no DNS/HTTP allowlist,
  rate limit, or byte accounting.
- No per-session worker reuse, supervisor daemon, seccomp user notification,
  pidfd cleanup, or multi-tenant scheduler. One launcher process handles one
  payload.
- The supervisor is not protected against its own SIGKILL. A leftover cgroup
  is possible if the launcher dies before cleanup. `--die-with-parent` covers
  bwrap when the launcher dies, not cgroup removal.
- No kernel exploit, fuzzing, side-channel, speculative-execution, or
  cross-tenant tests. Passing probes is not a security proof.
- The runtime is SnugPy `static-lean`, which the research report notes is
  non-PIE. This prototype does not change executable hardening.
- cgroup v1, non-delegated cgroup v2, and hosts without unprivileged user
  namespaces cannot run with the default policy. The missing-libseccomp and
  missing-delegation fail-closed paths are tested with mocks; a real
  non-delegated host and a real missing-userns host are **未验证**.
- Without the cgroup layer, timeout cleanup relies on killing bwrap's process
  group plus `--die-with-parent` and the PID namespace. A payload that calls
  `setsid()` is still killed when the PID namespace init dies, but this was
  tested only for the case in test 25.
