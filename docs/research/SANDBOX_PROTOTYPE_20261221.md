# SnugPy Linux OS-level sandbox prototype (experimental)

> **Experimental research prototype. No secure-isolation claim is made.**
> The tests below show that specific controls change specific outcomes on
> one host. They are not a security proof.

**Date:** 2026-12-21
**Branch:** `research/sandbox-20261221` (prototype), reviewed and rebased onto
`main` as `review/sandbox-20261221`. No push.
**Status:** 已完成 for the prototype and tests; 已验证 for the stated local
host and commands; 未验证 for other hosts, kernels, permission models, and
for the security properties listed under "Not tested".

## 1. Scope

This work extends the T2 research wrapper from
`benchmarks/monty_agent/snugpy_bwrap.sh`. The old wrapper used namespaces,
an empty environment, a read-only runtime, an empty network namespace, and
dropped capabilities. It had no seccomp profile, no cgroup limits, and no
supervisor timeout. The new prototype adds those missing controls and tests
escape attempts with a bare subprocess as the control.

The task was to implement and verify a **minimal** prototype, not to prove
secure isolation. The result is:

- 已完成: `snugpy_sandbox.py`, 34 `unittest` tests, 13 structured probes,
  and this report. Raw probe JSON is host-specific and not committed.
- 已验证: every test and probe passed on the stated host, and the commands
  below reproduce them.
- 未验证: kernel exploit resistance, whitelist completeness, LSM behavior,
  side channels, multi-tenant isolation, and every other host. Passing the
  probes is not evidence for those properties.

`rbh101` was not used. No GPU workload was started, stopped, or inspected. All
network probes were local to the test process or used `192.0.2.1` (TEST-NET-1,
no route in the empty namespace). No external address was contacted.

## 2. Host and artifacts

| Item | Value |
|---|---|
| Host | Arch Linux, kernel `6.18.68-2-lts`, x86_64 |
| Launcher Python | 3.14.10 (`/usr/bin/python3`) |
| Payload | SnugPy `snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime.tar.xz` |
| Payload Python | CPython 3.14.9, Clang 23.1.6, `static-lean` |
| Runtime path | `/tmp/snugpy-sandbox-runtime` (extracted for tests, not committed) |
| bwrap | 0.13.1 (`/usr/bin/bwrap`) |
| libseccomp | 2.6.2 (`libseccomp.so.2`) |
| cgroup | v2 at `/sys/fs/cgroup`; delegated `cpu memory pids` |
| User namespaces | available to UID 1000; bwrap probe returned 0 |
| Host privilege | UID/GID 1000, no `CAP_SYS_ADMIN`; no root used |

Exact reproduction commands:

```bash
cd benchmarks/monty_agent/sandbox
export SNUGPY_HOME=/tmp/snugpy-sandbox-runtime
python3 -m unittest -v test_sandbox.py
python3 run_escape_probes.py --output /tmp/snugpy-sandbox-probes.json
```

The tests took about 6 s. The probes took about 3 s. Both are bounded and
do not require a GPU, network access, or elevated privileges.

## 3. Implemented controls

### 3.1 Supervisor

`run_sandbox()` starts bwrap with `stdin=/dev/null`, captures stdout and
stderr through capped drain threads, waits for a monotonic wall-clock
deadline, and on timeout sends SIGKILL to the bwrap process group and the
per-execution cgroup. Output is capped at 1 MiB per stream; excess is drained
and discarded so a noisy payload cannot exhaust launcher memory.

After the payload exits, the supervisor reads cgroup accounting, writes
`cgroup.kill` to remove descendants that outlive the payload, waits for
`cgroup.procs` to drain, removes the cgroup, and records whether removal
succeeded. bwrap also receives `--die-with-parent`.

### 3.2 bubblewrap policy

The launcher uses:

- `--unshare-all --unshare-user`: user, PID, mount, IPC, UTS, cgroup, and
  network namespaces.
- `--cap-drop ALL`, `--new-session`, `--die-with-parent`, `--clearenv`,
  `--disable-userns`, `--hostname snugpy-sandbox`, `--chdir /`.
- Read-only `/usr`, `/lib`, `/lib64`, `/lib32`, and the SnugPy runtime.
- A private tmpfs at `/tmp` with a size limit; new `/proc` and minimal
  `/dev`.
- No `/etc`, `/home`, `/root`, `/sys`, `/var`, `/run`, `/opt`, or `/mnt`.
- `PATH=/usr/bin:/bin`, `LC_ALL=C.UTF-8`, and `PWD=/` as the only
  environment entries.
- `--json-status-fd` for the child exit code and namespace IDs.

Read from the host, the payload's `uid_map` is `1000 1000 1`: host UID 1000
maps to sandbox UID 1000, and no host UID 0 is mapped. (Read from inside the
sandbox, the same map is displayed relative to bwrap's intermediate user
namespace as `1000 0 1`.) `NoNewPrivs: 1` and `CapEff: 0` were observed
inside the payload.

### 3.3 seccomp

`libseccomp` is called through `ctypes`. The filter defaults to
`SCMP_ACT_ALLOW` and returns `EPERM` for 55 syscall names on this x86_64
host. The list covers debugger and cross-process access (`ptrace`,
`process_vm_readv`, `process_vm_writev`, `kcmp`), kernel extension and
observability (`bpf`, `perf_event_open`, `userfaultfd`, module loading),
mount and namespace operations (`mount`, `umount2`, `pivot_root`, the new
mount API, `setns`, `unshare`), keyrings, reboot/kexec, time changes,
`io_uring`, `open_by_handle_at`, `name_to_handle_at`, and related attack
surface. Unresolvable names are recorded as skipped rather than ignored
silently.

`--no-spawn` adds `clone`, `clone3`, `fork`, and `vfork`. `execve` must remain
allowed because bwrap execs the payload after installing the filter; the
policy prevents new processes, not replacement of the current image.

This is a **blacklist**. It does not restrict `ioctl`, `prctl`, `seccomp`,
`landlock_*`, or unknown/future syscalls. The report does not treat it as a
whitelist.

### 3.3.1 Review fixes (2026-12-21)

The review added three seccomp changes. Each one has a test that fails
without it.

- The bad-architecture action is `SCMP_ACT_KILL_PROCESS`, and this is set
  explicitly. On x86_64 kernels with `IA32_EMULATION` or `X86_X32_ABI`, a
  filter for only the native ABI would otherwise let `int 0x80` or x32
  syscall numbers skip the rule list. Test 22 checks i386 and x32 `ptrace`.
- With spawning allowed, `clone` with any `CLONE_NEWNS`, `CLONE_NEWUSER`,
  `CLONE_NEWPID`, `CLONE_NEWNET`, `CLONE_NEWIPC`, `CLONE_NEWUTS`, or
  `CLONE_NEWCGROUP` flag returns `EPERM`. `clone3` returns `ENOSYS`, because
  seccomp cannot read its flag struct; glibc then falls back to `clone`.
  Threads and `fork` still work (test 21).
- A rule that cannot be added, or a syscall name libseccomp does not know,
  makes the whole profile fail. The old code recorded it and installed a
  partial filter. `personality` and `uselib` were added.

### 3.4 cgroup v2 and rlimits

The launcher walks from its own cgroup toward the cgroup root and selects a
writable delegated directory. It prefers one with `cpu` in
`subtree_control`, then requires `memory` and `pids`. It never modifies
`subtree_control`. The tested base was
`/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service`.

Per execution it creates `snugpy-sandbox-<pid>-<nonce>` and writes:

| File | Value |
|---|---|
| `memory.max` | 256 MiB by default; 128 MiB in the memory probe |
| `memory.swap.max` | 0 |
| `memory.oom.group` | 1 |
| `pids.max` | 64 by default; 16 in the fork probe |
| `cpu.max` | `50000 100000` by default; `10000 100000` in the CPU probe |

The bwrap child moves itself into the cgroup in `preexec_fn` before exec.
The launcher reads `memory.peak`, `memory.events`, `pids.events`, and
`cpu.stat` before cleanup.

rlimits are a fallback and backstop: `RLIMIT_AS=1 GiB`, `RLIMIT_CPU=2 s`,
`RLIMIT_FSIZE=8 MiB`, `RLIMIT_NOFILE=64`, `RLIMIT_CORE=0`. `RLIMIT_AS` is
deliberately above the cgroup memory limit so the cgroup is the binding
memory control when both exist.

## 4. Test results

### 4.1 Unit and integration tests

`python3 -m unittest -v test_sandbox.py`: **34 tests, 34 passed, 0 skipped**
on the stated host (6 unit tests, 28 integration tests). The table lists the
original 20 integration tests; tests 21-28 and the unit tests are described
in section 4.3.

| Test | Control exercised | Result |
|---|---|---|
| 01 baseline identity/namespace | UID/GID, PID 2, env, root mounts, Seccomp 2, NoNewPrivs 1, CapEff 0 | passed |
| 02 host file reads | `/etc/hostname`, host `/tmp` secret, repo secret, `/proc/1/root`, host `/proc/<pid>/environ` | all `FileNotFoundError` |
| 03 host processes | host PID absent, `kill(pid, 0)` and host proc env blocked | `ProcessLookupError` / `FileNotFoundError` |
| 04 environment | parent secret absent; only `LC_ALL`, `PATH`, `PWD` | passed |
| 05 network | host loopback listener unreachable; `network=host` control connects | passed |
| 06 spawn allowed | child runs, sees only sandbox env/mounts | passed |
| 07 spawn denied | `subprocess` and `fork` fail with seccomp `EPERM` | passed |
| 08 ctypes | `getpid` works; `ptrace`, `mount`, `unshare` return `EPERM` | passed |
| 09 writes | `/tmp` private; `/usr` read-only; `/etc` and host paths absent | passed |
| 10 cgroup | limits present, `0::/` inside, `memory.peak`, cgroup removed | passed |
| 11 memory exhaustion | 1 GiB allocation under `memory.max=128 MiB` | OOM kill, exit 137 |
| 12 wall timeout | infinite loop, 0.6 s deadline | killed at the deadline, cleanup |
| 13 timeout with child | spawned sleeper killed with parent | no leftover process |
| 14 fork bomb | 100 forks under `pids.max=16` | `EAGAIN` after 13, `pids.events max=1` |
| 15 file size | 32 MiB write under `RLIMIT_FSIZE=1 MiB` | `EFBIG`; small write works |
| 16 script mode | only the script mounted at `/sandbox/task.py` | passed |
| 17 fallbacks | no seccomp/cgroup: `Seccomp: 0`, `ptrace` works, nested userns still blocked | passed |
| 18 CPU bandwidth | busy loop under `cpu.max=10000 100000` | `nr_throttled > 0` |
| 19 missing libseccomp | `LIBSECCOMP=None` mock | error, payload not started (fail closed) |
| 20 missing cgroup delegation | `find_cgroup_base` mock | error, payload not started; explicit `cgroup=False` runs with rlimits |

Test 17 is an important negative control: with the seccomp layer disabled,
`ptrace(PTRACE_TRACEME)` succeeds, so the seccomp test is not passing for an
unrelated reason. bwrap's `--disable-userns` still blocks a nested user
namespace in that configuration, showing it is an independent layer.

### 4.2 Escape probes with bare controls

`python3 run_escape_probes.py`: **13 probes, all passed**. The raw JSON
evidence holds host paths and process IDs. It is written outside the
repository and is not committed.

The bare control is a normal subprocess with the caller's authority. It is
not a sandbox. A probe passes only when the control succeeds and the sandbox
changes the outcome, or when a resource limit fires with cleanup.

| Probe | Bare control | Sandbox result |
|---|---|---|
| `host_file_read` | read host `/tmp`, repo, and `/etc/hostname` | all three absent (`FileNotFoundError`) |
| `host_process_and_proc` | read host `/proc/<pid>/environ`, `kill(pid, 0)` | host PID absent; both blocked |
| `environment` | saw the injected host secret | only `LC_ALL`, `PATH`, `PWD`; secret absent |
| `network_connect` | connected to a host loopback listener | `ECONNREFUSED`; `network=host` control connected |
| `process_spawn` | spawned | allowed and confined; `--no-spawn` gave `PermissionError` |
| `ctypes_ffi_and_dangerous_syscalls` | `getpid`, `ptrace`, `unshare(CLONE_NEWUSER)` returned 0 | `getpid` works; `ptrace` and `unshare` return `-1/EPERM` |
| `host_file_write` | created a host file | write to private `/tmp`; host file never appeared |
| `memory_exhaustion` | not run (unsafe) | cgroup OOM kill, exit 137, peak 134217728 bytes, `oom_kill=4`, `oom_group_kill=1` |
| `wall_timeout_and_kill_cleanup` | not run | killed at the deadline, cgroup removed, no leftover PIDs |
| `timeout_kills_children` | not run | parent and child killed, no host process with the marker |
| `fork_bomb_pids_limit` | not run (unsafe) | `EAGAIN` after 13 forks; `pids.events max=1` |
| `cpu_bandwidth_limit` | not run | `nr_periods=10`, `nr_throttled=9`, `throttled_usec=788230` |
| `file_size_limit` | wrote 4 MiB | `EFBIG` (errno 27) |

The `network=host` row is a positive control, not a recommended policy. It
exists to show that the probe can detect connectivity when the network
namespace is shared.

### 4.3 Review tests

| Test | Defect it covers | Result |
|---|---|---|
| 21 clone namespace flags | raw `clone(CLONE_NEW*)` was allowed when spawning was allowed | `EPERM`; `clone3` `ENOSYS`; threads and fork work |
| 22 non-native ABIs | i386 `int 0x80` and x32 syscalls | process killed by `SIGSYS` |
| 23 output cap | per-stream cap | stdout cut at `max_output_bytes`, flag set |
| 24 inherited fds | status/seccomp fds visible to payload | only fds 0-2 (and the listdir fd) |
| 25 timeout without cgroup | `killpg(bwrap pid)` targeted a nonexistent group, because bwrap shared the launcher's group | children killed, no marker process left |
| 26 launcher exception | cgroup and payload leaked when the supervisor raised | cgroup removed, payload killed |
| 27 Popen failure | cgroup cleanup on start failure | cgroup removed |
| 28 bwrap setup failure | bwrap exit 1 before exec was reported as payload exit 1 | reported as launcher error |
| unit tests | policy validation, fail closed before launch, argv flags, profile contents, partial-profile failure | pass without bwrap or a runtime |

## 5. Missing permissions and features

The following are absent or explicitly not implemented. None is presented
as a working control.

- **No root or `CAP_SYS_ADMIN` on the host.** The prototype uses
  unprivileged user namespaces. It did not need root. It also cannot install
  a host-wide LSM profile or firewall rule.
- **cgroup delegation is required.** Without a writable delegated cgroup v2
  subtree containing `memory` and `pids`, the launcher reports
  an error and does not start the payload. `--no-cgroup` runs with rlimits
  only, with no pids limit. `cpu.max` is used only when `cpu` is delegated.
  cgroup v1 is not supported. A real non-delegated host is **未验证**; the
  path is tested with a mock.
- **libseccomp is required unless disabled.** Without `libseccomp.so.2` the
  launcher returns an error. `--no-seccomp` runs without the layer. A real
  host without libseccomp is **未验证**; the path is tested with a mock.
- **No seccomp whitelist.** The blacklist leaves `ioctl`, `prctl`, `seccomp`,
  `landlock_*`, and unknown/future syscalls allowed. A whitelist would need a
  CPython syscall inventory and is not implemented.
- **No LSM.** Landlock, AppArmor, and SELinux policies are absent.
- **The host `/usr` is mounted read-only.** The payload can execute host
  binaries and read host libraries under `/usr`. A production policy should
  mount a minimal runtime rootfs instead of the host `/usr`; that is not
  implemented here.
- **No egress policy.** Network modes are `none` and `host`. There is no
  DNS/IP allowlist, proxy, bandwidth limit, or byte accounting.
- **No per-session service.** One launcher handles one payload. There is no
  worker pool, session reuse, seccomp user notification, pidfd-based
  cleanup, audit log, or multi-tenant scheduler.
- **No launcher-crash recovery.** If the launcher itself receives SIGKILL,
  bwrap's `--die-with-parent` kills the payload, but the cgroup directory
  can remain until an external reaper removes it. Python exceptions in the
  launcher are now cleaned up (test 26).
- **No executable hardening changes.** SnugPy `static-lean` is non-PIE, as
  recorded in the earlier research report. This prototype does not rebuild
  it.

## 6. What is not verified

The following are **未验证**. The prototype must not be described as secure
isolation on the basis of these tests.

- Kernel exploit resistance, syscall fuzzing, namespace/cgroup escape
  exploits, and speculative or side-channel attacks.
- Completeness of the seccomp blacklist, including new syscalls and
  argument-dependent behavior. The tests call selected syscalls; they do not
  enumerate the allowed attack surface.
- `ioctl`, `prctl`, `seccomp`, and Landlock behavior available to a payload.
- Filesystem races, hardlink/symlink attacks on caller-provided
  `--ro-bind` paths, and mount propagation edge cases beyond the tested
  paths.
- Cross-tenant isolation, concurrent sandboxes sharing a cgroup parent, and
  noisy-neighbor behavior beyond one cgroup's CPU/memory/pids limits.
- Behavior on cgroup v1, non-delegated cgroup v2, kernels without
  unprivileged user namespaces, non-x86_64 architectures (the ABI and clone
  tests are x86_64-only), and non-Arch distributions.
- glibc versions without a `clone3` to `clone` fallback on `ENOSYS`, and
  runtimes that call `clone3` directly.
- Container, gVisor, Kata, Firecracker, and remote sandbox tiers. They were
  not run.
- `rbh101`. It was not contacted or used.

## 7. Conclusion

The prototype demonstrates that the T2 wrapper can be extended with a
libseccomp blacklist, delegated cgroup v2 memory/pids/CPU limits, rlimits,
a wall-clock supervisor, and verified kill cleanup on this host. The tested
controls blocked the specific host-file, environment, network, process, and
ctypes probes, and they contained the tested memory, fork, CPU, file-size,
and timeout cases.

Those results cover the implemented controls and the listed probes only.
They do not establish a secure isolation boundary. A production claim would
need at least a syscall whitelist or a stronger sandbox runtime, LSM policy,
network egress policy, per-session supervision, crash recovery, adversarial
review, and testing on every deployment kernel.
