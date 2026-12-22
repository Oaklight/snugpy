#!/usr/bin/env python3
"""Minimal Linux OS-level sandbox launcher for SnugPy (research prototype).

Layers, from outer to inner:

1. A supervisor with a wall-clock deadline, capped output, and kill cleanup.
2. cgroup v2 ``memory.max``, ``memory.swap.max``, ``pids.max``, and
   ``cpu.max`` when the caller has a delegated writable cgroup.
3. rlimits for address space, CPU seconds, file size, open files, and core
   dumps.
4. bubblewrap namespaces, a read-only runtime mount, a private tmpfs, an
   empty network namespace, an empty environment, dropped capabilities,
   ``no_new_privs``, and no nested user namespaces.
5. A libseccomp-generated blacklist of dangerous syscalls, with
   argument-filtered ``clone`` namespace flags and a kill-process action for
   non-native syscall ABIs (i386 ``int 0x80``, x32).

Requested layers fail closed: if the policy asks for seccomp or cgroup
limits and the host cannot provide them, the payload is not started. Pass
``seccomp=False`` / ``cgroup=False`` (``--no-seccomp`` / ``--no-cgroup``) to
run with fewer controls explicitly.

EXPERIMENTAL RESEARCH PROTOTYPE, not a production sandbox. No
secure-isolation claim is made. Tested controls and unverified
kernel/security guarantees are separated in
``docs/research/SANDBOX_PROTOTYPE_20261221.md``.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import json
import os
import platform
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

BWRAP = shutil.which("bwrap")
LIBSECCOMP = ctypes.util.find_library("seccomp")
MIB = 1024 * 1024

# Blacklist, not a whitelist. A blacklist cannot cover unknown or future
# kernel attack surface; see the report for what this does not prove.
BASE_BLOCKED_SYSCALLS = (
    "acct",
    "add_key",
    "adjtimex",
    "bpf",
    "chroot",
    "clock_adjtime",
    "clock_settime",
    "delete_module",
    "fanotify_init",
    "finit_module",
    "fsconfig",
    "fsmount",
    "fsopen",
    "fspick",
    "init_module",
    "io_uring_enter",
    "io_uring_register",
    "io_uring_setup",
    "ioperm",
    "iopl",
    "kcmp",
    "keyctl",
    "kexec_file_load",
    "kexec_load",
    "lookup_dcookie",
    "mount",
    "mount_setattr",
    "move_mount",
    "name_to_handle_at",
    "nfsservctl",
    "open_by_handle_at",
    "open_tree",
    "perf_event_open",
    "personality",
    "pidfd_getfd",
    "pivot_root",
    "process_vm_readv",
    "process_vm_writev",
    "ptrace",
    "quotactl",
    "quotactl_fd",
    "reboot",
    "request_key",
    "setdomainname",
    "sethostname",
    "setns",
    "settimeofday",
    "swapon",
    "swapoff",
    "syslog",
    "umount2",
    "unshare",
    "uselib",
    "userfaultfd",
    "vhangup",
)
SPAWN_SYSCALLS = ("clone", "clone3", "fork", "vfork")
# clone() flags that create namespaces. CLONE_NEWTIME is omitted: in clone()
# that bit belongs to the exit-signal field. clone3() passes flags in a struct
# that seccomp cannot inspect, so it returns ENOSYS and libc falls back to
# clone(), where the flags are checked.
CLONE_NAMESPACE_FLAGS = {
    "CLONE_NEWNS": 0x00020000,
    "CLONE_NEWCGROUP": 0x02000000,
    "CLONE_NEWUTS": 0x04000000,
    "CLONE_NEWIPC": 0x08000000,
    "CLONE_NEWUSER": 0x10000000,
    "CLONE_NEWPID": 0x20000000,
    "CLONE_NEWNET": 0x40000000,
}
REQUIRED_CGROUP_CONTROLLERS = ("memory", "pids")

SCMP_ACT_ALLOW = 0x7FFF0000
SCMP_ACT_ERRNO = 0x00050000
SCMP_ACT_KILL_PROCESS = 0x80000000
SCMP_FLTATR_ACT_BADARCH = 2
SCMP_CMP_MASKED_EQ = 7
NR_SCMP_ERROR = -1
EPERM = 1
ENOSYS = 38


class SandboxError(RuntimeError):
    """Raised when the launcher cannot construct the requested sandbox."""


@dataclass(frozen=True)
class SandboxPolicy:
    """Policy for one sandboxed execution.

    Attributes:
        runtime: Extracted SnugPy runtime directory, mounted read-only.
        python: Interpreter path. Defaults to ``runtime/bin/python3``.
        code: Python source passed with ``-c``.
        script: Host script mounted read-only at ``/sandbox/task.py``.
        wall_timeout_s: Supervisor wall-clock deadline in seconds.
        memory_max_mb: cgroup v2 memory.max.
        tmpfs_mb: Size of the private /tmp tmpfs.
        pids_max: cgroup v2 pids.max.
        cpu_max: cgroup v2 cpu.max value, for example ``50000 100000``.
            Applied only when ``cpu`` is delegated; check ``cgroup.limits``.
        rlimit_as_mb: RLIMIT_AS. Set above memory_max_mb so the cgroup is the
            binding memory control when both are available.
        rlimit_cpu_s: RLIMIT_CPU, an integer-second per-process backstop.
        rlimit_fsize_mb: RLIMIT_FSIZE, or None to leave it unchanged.
        rlimit_nofile: RLIMIT_NOFILE soft and hard limit.
        network: ``none`` for an empty network namespace, ``host`` to share
            the caller's network namespace (no network isolation).
        allow_spawn: Allow fork/clone/exec inside the namespace. When false,
            seccomp denies process creation after bwrap execs the payload.
        seccomp: Install the libseccomp blacklist. The run fails if the
            profile cannot be built.
        cgroup: Require a delegated cgroup v2 subtree with memory and pids.
            The run fails if it is unavailable. When false, there is no
            pids limit: RLIMIT_NPROC is per-UID and is not set.
        extra_ro_binds: Additional read-only host paths, mounted at the same
            path. Each one widens the filesystem policy.
        env: Environment variables set after ``--clearenv``.
        max_output_bytes: Cap on captured stdout and stderr per stream.
    """

    runtime: Path
    python: Path | None = None
    code: str | None = None
    script: Path | None = None
    wall_timeout_s: float = 5.0
    memory_max_mb: int = 256
    tmpfs_mb: int = 64
    pids_max: int = 64
    cpu_max: str = "50000 100000"
    rlimit_as_mb: int = 1024
    rlimit_cpu_s: int = 2
    rlimit_fsize_mb: int | None = 8
    rlimit_nofile: int = 64
    network: str = "none"
    allow_spawn: bool = True
    seccomp: bool = True
    cgroup: bool = True
    extra_ro_binds: tuple[Path, ...] = ()
    env: tuple[tuple[str, str], ...] = (
        ("PATH", "/usr/bin:/bin"),
        ("LC_ALL", "C.UTF-8"),
    )
    max_output_bytes: int = MIB


@dataclass
class SandboxCgroup:
    """A per-execution cgroup v2 directory."""

    base: Path
    policy: SandboxPolicy
    path: Path = field(init=False)
    controllers: set[str] = field(default_factory=set)
    limits: dict[str, str] = field(default_factory=dict)
    enabled: bool = False

    def __post_init__(self) -> None:
        name = f"snugpy-sandbox-{os.getpid()}-{time.monotonic_ns()}"
        self.path = self.base / name

    def create(self) -> None:
        self.path.mkdir()
        self.controllers = set((self.path / "cgroup.controllers").read_text().split())
        missing = set(REQUIRED_CGROUP_CONTROLLERS) - self.controllers
        if missing:
            raise OSError(f"controllers missing in new cgroup: {sorted(missing)}")
        if "memory" in self.controllers:
            self._write("memory.max", str(self.policy.memory_max_mb * MIB))
            if (self.path / "memory.swap.max").exists():
                self._write("memory.swap.max", "0")
            if (self.path / "memory.oom.group").exists():
                self._write("memory.oom.group", "1")
        if "pids" in self.controllers:
            self._write("pids.max", str(self.policy.pids_max))
        if "cpu" in self.controllers:
            self._write("cpu.max", self.policy.cpu_max)
        self.limits = self._read_limits()
        self.enabled = True

    def _write(self, name: str, value: str) -> None:
        (self.path / name).write_text(value)

    def _read_limits(self) -> dict[str, str]:
        limits: dict[str, str] = {}
        for name in ("memory.max", "memory.swap.max", "pids.max", "cpu.max"):
            path = self.path / name
            if path.exists():
                try:
                    limits[name] = path.read_text().strip()
                except OSError:
                    pass
        return limits

    def attach_self(self) -> None:
        """Move the calling process into this cgroup (used in preexec_fn)."""
        (self.path / "cgroup.procs").write_text(str(os.getpid()))

    def members(self) -> list[int]:
        try:
            return [
                int(item) for item in (self.path / "cgroup.procs").read_text().split()
            ]
        except (FileNotFoundError, ProcessLookupError):
            return []

    def _events(self, name: str) -> dict[str, int]:
        path = self.path / name
        if not path.exists():
            return {}
        events: dict[str, int] = {}
        for line in path.read_text().splitlines():
            key, _, value = line.partition(" ")
            if value.strip().isdigit():
                events[key] = int(value)
        return events

    def snapshot(self) -> dict:
        """Read accounting before the cgroup is destroyed."""
        info: dict = {
            "enabled": self.enabled,
            "path": str(self.path),
            "base": str(self.base),
            "controllers": sorted(self.controllers),
            "limits": self.limits,
        }
        if not self.enabled:
            return info
        peak = self.path / "memory.peak"
        if peak.exists():
            try:
                info["memory_peak_bytes"] = int(peak.read_text().strip())
            except (OSError, ValueError):
                pass
        info["memory_events"] = self._events("memory.events")
        info["pids_events"] = self._events("pids.events")
        cpu_stat = self.path / "cpu.stat"
        if cpu_stat.exists():
            stats: dict[str, int] = {}
            for line in cpu_stat.read_text().splitlines():
                key, _, value = line.partition(" ")
                if value.strip().isdigit():
                    stats[key] = int(value)
            info["cpu_stat"] = stats
        info["members_before_cleanup"] = self.members()
        return info

    def kill(self) -> None:
        """Kill all members, including descendants that outlive the payload."""
        if not self.enabled:
            return
        kill_file = self.path / "cgroup.kill"
        try:
            if kill_file.exists():
                kill_file.write_text("1")
            else:
                for pid in self.members():
                    try:
                        os.kill(pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            pass

    def wait_empty(self, timeout_s: float = 3.0) -> list[int]:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            members = self.members()
            if not members:
                return []
            # Without cgroup.kill, members can fork between reads; repeat.
            self.kill()
            time.sleep(0.01)
        return self.members()

    def cleanup(self) -> dict:
        """Kill leftovers, wait for the cgroup to drain, and remove it."""
        if not self.enabled:
            return {"removed": False, "leftover_pids": []}
        self.kill()
        leftover = self.wait_empty()
        removed = False
        try:
            self.path.rmdir()
            removed = True
        except OSError:
            pass
        return {"removed": removed, "leftover_pids": leftover}


def _cgroup2_root() -> Path | None:
    try:
        lines = Path("/proc/self/mountinfo").read_text().splitlines()
    except OSError:
        return None
    for line in lines:
        fields = line.split()
        if " - " not in line or len(fields) < 7:
            continue
        try:
            separator = fields.index("-")
        except ValueError:
            continue
        if fields[separator + 1] == "cgroup2":
            return Path(fields[4])
    return None


def _current_cgroup_relative() -> str | None:
    try:
        lines = Path("/proc/self/cgroup").read_text().splitlines()
    except OSError:
        return None
    for line in lines:
        if line.startswith("0::"):
            return line.split("::", 1)[1]
    return None


def find_cgroup_base(
    required: tuple[str, ...] = REQUIRED_CGROUP_CONTROLLERS,
    preferred: tuple[str, ...] = ("cpu",),
) -> tuple[Path | None, dict]:
    """Find a writable delegated cgroup v2 directory.

    The search walks from the caller's cgroup toward the cgroup root and only
    accepts directories whose subtree_control already delegates the required
    controllers. It never modifies subtree_control. A candidate that also
    delegates ``preferred`` (cpu by default) wins over a closer candidate
    without it, so the CPU bandwidth limit is available when possible.
    """
    root = _cgroup2_root()
    if root is None:
        return None, {"enabled": False, "reason": "cgroup2 is not mounted"}
    relative = _current_cgroup_relative()
    if relative is None:
        return None, {"enabled": False, "reason": "cannot read /proc/self/cgroup"}
    current = root / relative.lstrip("/")
    candidates = [current]
    candidates.extend(parent for parent in current.parents if parent != root.parent)
    fallback: tuple[Path, dict] | None = None
    for base in candidates:
        try:
            controllers = set((base / "cgroup.controllers").read_text().split())
            subtree = set((base / "cgroup.subtree_control").read_text().split())
        except OSError:
            continue
        if not set(required).issubset(controllers):
            continue
        if not set(required).issubset(subtree):
            continue
        if not os.access(base, os.W_OK):
            continue
        if not os.access(base / "cgroup.procs", os.W_OK):
            continue
        info = {
            "enabled": True,
            "base": str(base),
            "controllers": sorted(controllers),
            "subtree_control": sorted(subtree),
        }
        if set(preferred).issubset(subtree):
            return base, info
        if fallback is None:
            fallback = (base, info)
    if fallback is not None:
        return fallback
    return None, {
        "enabled": False,
        "reason": (
            "no writable delegated cgroup with "
            f"{', '.join(required)} in subtree_control"
        ),
        "cgroup2_root": str(root),
        "current_cgroup": relative,
    }


class _ScmpArgCmp(ctypes.Structure):
    _fields_ = [
        ("arg", ctypes.c_uint),
        ("op", ctypes.c_int),
        ("datum_a", ctypes.c_uint64),
        ("datum_b", ctypes.c_uint64),
    ]


class _ScmpVersion(ctypes.Structure):
    _fields_ = [
        ("major", ctypes.c_uint32),
        ("minor", ctypes.c_uint32),
        ("micro", ctypes.c_uint32),
    ]


def _load_libseccomp():
    if not LIBSECCOMP:
        return None, {"enabled": False, "reason": "libseccomp not found"}
    try:
        lib = ctypes.CDLL(LIBSECCOMP)
        lib.seccomp_init.argtypes = [ctypes.c_uint32]
        lib.seccomp_init.restype = ctypes.c_void_p
        lib.seccomp_release.argtypes = [ctypes.c_void_p]
        lib.seccomp_release.restype = None
        lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
        lib.seccomp_syscall_resolve_name.restype = ctypes.c_int
        # seccomp_rule_add() is variadic; the _array form has a fixed ABI.
        lib.seccomp_rule_add_array.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_int,
            ctypes.c_uint,
            ctypes.POINTER(_ScmpArgCmp),
        ]
        lib.seccomp_rule_add_array.restype = ctypes.c_int
        lib.seccomp_attr_set.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32]
        lib.seccomp_attr_set.restype = ctypes.c_int
        lib.seccomp_arch_native.argtypes = []
        lib.seccomp_arch_native.restype = ctypes.c_uint32
        lib.seccomp_export_bpf.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.seccomp_export_bpf.restype = ctypes.c_int
    except (OSError, AttributeError) as exc:
        return None, {"enabled": False, "reason": f"libseccomp unusable: {exc}"}
    info: dict = {"enabled": True, "library": LIBSECCOMP}
    try:
        lib.seccomp_version.argtypes = []
        lib.seccomp_version.restype = ctypes.POINTER(_ScmpVersion)
        version = lib.seccomp_version().contents
        info["version"] = f"{version.major}.{version.minor}.{version.micro}"
    except (OSError, AttributeError, ValueError):
        pass
    return lib, info


def build_seccomp_profile(allow_spawn: bool) -> tuple[object | None, dict]:
    """Build and export a seccomp BPF program for bwrap ``--seccomp``.

    Returns an open binary file positioned at offset zero, or None with a
    reason. Any rule that cannot be added makes the whole profile fail, so a
    partial filter is never returned. The caller must keep the file open
    until bwrap has started.

    The filter only matches the native ABI. Syscalls from any other ABI
    (i386 ``int 0x80`` and x32 on x86_64) kill the process.
    """
    lib, info = _load_libseccomp()
    if lib is None:
        return None, info
    rules: list[tuple[str, int, tuple[_ScmpArgCmp, ...]]] = [
        (name, SCMP_ACT_ERRNO | EPERM, ()) for name in BASE_BLOCKED_SYSCALLS
    ]
    if allow_spawn:
        rules += [
            ("clone", SCMP_ACT_ERRNO | EPERM, (_ScmpArgCmp(0, SCMP_CMP_MASKED_EQ, flag, flag),))
            for flag in CLONE_NAMESPACE_FLAGS.values()
        ]
        rules.append(("clone3", SCMP_ACT_ERRNO | ENOSYS, ()))
    else:
        rules += [(name, SCMP_ACT_ERRNO | EPERM, ()) for name in SPAWN_SYSCALLS]
    ctx = lib.seccomp_init(SCMP_ACT_ALLOW)
    if not ctx:
        return None, {"enabled": False, "reason": "seccomp_init failed"}
    blocked: list[str] = []
    skipped: list[str] = []
    try:
        rc = lib.seccomp_attr_set(ctx, SCMP_FLTATR_ACT_BADARCH, SCMP_ACT_KILL_PROCESS)
        if rc != 0:
            return None, {"enabled": False, "reason": f"bad-arch action failed: {rc}"}
        for name, action, args in rules:
            number = lib.seccomp_syscall_resolve_name(name.encode())
            if number == NR_SCMP_ERROR:
                return None, {
                    "enabled": False,
                    "reason": f"libseccomp does not know syscall {name}",
                }
            if number < 0:
                # A pseudo-syscall number: the name does not exist on this arch.
                skipped.append(name)
                continue
            array = (_ScmpArgCmp * len(args))(*args) if args else None
            rc = lib.seccomp_rule_add_array(ctx, action, number, len(args), array)
            if rc != 0:
                return None, {
                    "enabled": False,
                    "reason": f"seccomp rule for {name} failed: {rc}",
                }
            if name not in blocked:
                blocked.append(name)
        # The fd must outlive this function: bwrap reads it after exec.
        exported = tempfile.TemporaryFile(  # noqa: SIM115
            prefix="snugpy-seccomp-", suffix=".bpf"
        )
        rc = lib.seccomp_export_bpf(ctx, exported.fileno())
        if rc != 0:
            exported.close()
            return None, {
                "enabled": False,
                "reason": f"seccomp_export_bpf failed: {rc}",
            }
        exported.seek(0)
    finally:
        lib.seccomp_release(ctx)
    info.update(
        {
            "enabled": True,
            "default_action": "allow",
            "blocked_errno": "EPERM",
            "blocked_syscalls": blocked,
            "skipped_syscalls": skipped,
            "clone_flags_denied": sorted(CLONE_NAMESPACE_FLAGS) if allow_spawn else [],
            "enosys_syscalls": ["clone3"] if allow_spawn else [],
            "native_arch": lib.seccomp_arch_native(),
            "bad_arch_action": "kill_process",
            "allow_spawn": allow_spawn,

        }
    )
    return exported, info


def _bwrap_version() -> str | None:
    if not BWRAP:
        return None
    try:
        completed = subprocess.run(
            [BWRAP, "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return completed.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def _probe_user_namespaces() -> dict:
    if not BWRAP:
        return {"available": False, "reason": "bwrap not found"}
    true_binary = Path("/usr/bin/true")
    if not true_binary.exists():
        return {"available": False, "reason": "/usr/bin/true is missing"}
    argv = [
        BWRAP,
        "--unshare-user",
        "--unshare-pid",
        "--ro-bind",
        "/usr",
        "/usr",
        "--ro-bind-try",
        "/lib",
        "/lib",
        "--ro-bind-try",
        "/lib64",
        "/lib64",
        "--symlink",
        "usr/bin",
        "/bin",
        str(true_binary),
    ]
    try:
        completed = subprocess.run(
            argv, capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"available": False, "reason": str(exc)}
    return {
        "available": completed.returncode == 0,
        "returncode": completed.returncode,
        "stderr": completed.stderr.strip()[:300],
    }


def detect_features() -> dict:
    """Probe host support without changing host configuration."""
    cgroup_base, cgroup_info = find_cgroup_base()
    _, seccomp_info = _load_libseccomp()
    return {
        "kernel": platform.release(),
        "machine": platform.machine(),
        "bwrap": {"path": BWRAP, "version": _bwrap_version()},
        "user_namespaces": _probe_user_namespaces(),
        "cgroup_v2": {"base": str(cgroup_base) if cgroup_base else None, **cgroup_info},
        "seccomp": seccomp_info,
    }


def build_bwrap_argv(
    policy: SandboxPolicy,
    python: Path,
    seccomp_fd: int | None,
    status_fd: int,
) -> list[str]:
    """Build the bwrap command line. No shell is involved."""
    runtime = policy.runtime.resolve()
    argv = [
        BWRAP,
        "--unshare-all",
        "--unshare-user",
        "--die-with-parent",
        "--new-session",
        "--cap-drop",
        "ALL",
        "--clearenv",
        "--disable-userns",
        "--hostname",
        "snugpy-sandbox",
        "--chdir",
        "/",
        "--size",
        str(policy.tmpfs_mb * MIB),
        "--tmpfs",
        "/tmp",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--ro-bind",
        "/usr",
        "/usr",
        "--ro-bind-try",
        "/lib",
        "/lib",
        "--ro-bind-try",
        "/lib64",
        "/lib64",
        "--ro-bind-try",
        "/lib32",
        "/lib32",
        "--symlink",
        "usr/bin",
        "/bin",
    ]
    if runtime != Path("/usr"):
        argv += ["--ro-bind", str(runtime), str(runtime)]
    for path in policy.extra_ro_binds:
        resolved = path.resolve()
        argv += ["--ro-bind", str(resolved), str(resolved)]
    if policy.script is not None:
        argv += [
            "--dir",
            "/sandbox",
            "--ro-bind",
            str(policy.script.resolve()),
            "/sandbox/task.py",
        ]
    for key, value in policy.env:
        argv += ["--setenv", key, value]
    if policy.network == "host":
        argv += ["--share-net"]
    elif policy.network != "none":
        raise SandboxError(f"unknown network policy: {policy.network}")
    if seccomp_fd is not None:
        argv += ["--seccomp", str(seccomp_fd)]
    argv += ["--json-status-fd", str(status_fd), "--", str(python), "-s"]
    if policy.script is not None:
        argv.append("/sandbox/task.py")
    else:
        argv += ["-c", policy.code or ""]
    return argv


def _drain(stream, buffer: bytearray, truncated: list[bool], limit: int) -> None:
    while True:
        chunk = stream.read(65536)
        if not chunk:
            break
        if len(buffer) < limit:
            take = min(len(chunk), limit - len(buffer))
            buffer.extend(chunk[:take])
            if take < len(chunk):
                truncated[0] = True
        else:
            truncated[0] = True


def _kill_launcher(process: subprocess.Popen, cgroup: SandboxCgroup | None) -> None:
    if cgroup is not None:
        cgroup.kill()
    try:
        # bwrap leads its own process group (start_new_session=True).
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        try:
            process.kill()
        except ProcessLookupError:
            pass


def _read_bwrap_status(status_file) -> dict:
    try:
        status_file.seek(0)
        text = status_file.read().decode("utf-8", "replace")
    except OSError:
        return {}
    status: dict = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            status.update(json.loads(line))
        except json.JSONDecodeError:
            continue
    return status


def _rlimit_preexec(cgroup: SandboxCgroup | None, policy: SandboxPolicy):
    limits: list[tuple[int, int]] = [
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_AS, policy.rlimit_as_mb * MIB),
        (resource.RLIMIT_CPU, policy.rlimit_cpu_s),
        (resource.RLIMIT_NOFILE, policy.rlimit_nofile),
    ]
    if policy.rlimit_fsize_mb is not None:
        limits.append((resource.RLIMIT_FSIZE, policy.rlimit_fsize_mb * MIB))

    def _preexec() -> None:
        if cgroup is not None:
            cgroup.attach_self()
        for which, value in limits:
            resource.setrlimit(which, (value, value))

    return _preexec


def _validate_policy(policy: SandboxPolicy) -> None:
    if policy.network not in ("none", "host"):
        raise SandboxError(f"unknown network policy: {policy.network}")
    if not policy.wall_timeout_s > 0:
        raise SandboxError("wall_timeout_s must be positive")
    for name in (
        "memory_max_mb",
        "tmpfs_mb",
        "pids_max",
        "rlimit_as_mb",
        "rlimit_cpu_s",
        "rlimit_nofile",
        "max_output_bytes",
    ):
        if getattr(policy, name) <= 0:
            raise SandboxError(f"{name} must be positive")
    if policy.rlimit_fsize_mb is not None and policy.rlimit_fsize_mb <= 0:
        raise SandboxError("rlimit_fsize_mb must be positive or None")
    quota, _, period = policy.cpu_max.partition(" ")
    if not (quota == "max" or quota.isdigit()) or not (period == "" or period.isdigit()):
        raise SandboxError(f"cpu_max must be '<quota|max> [period]': {policy.cpu_max}")


def run_sandbox(policy: SandboxPolicy, *, features: dict | None = None) -> dict:
    """Run one payload under the policy and return a structured result.

    A requested seccomp or cgroup layer that cannot be set up is an error and
    the payload is not started. The per-execution cgroup, temporary files,
    and the bwrap process group are cleaned up on every exit path.
    """
    started = time.monotonic()
    features = detect_features() if features is None else features

    runtime = policy.runtime.resolve()
    python = (policy.python or runtime / "bin" / "python3").resolve()
    result: dict = {
        "ok": False,
        "error": None,
        "timed_out": False,
        "exit_code": None,
        "signal": None,
        "stdout": "",
        "stderr": "",
        "stdout_truncated": False,
        "stderr_truncated": False,
        "oom_killed": False,
        "duration_ms": None,
        "policy": {
            "runtime": str(runtime),
            "python": str(python),
            "network": policy.network,
            "allow_spawn": policy.allow_spawn,
            "seccomp": policy.seccomp,
            "cgroup": policy.cgroup,
            "wall_timeout_s": policy.wall_timeout_s,
            "memory_max_mb": policy.memory_max_mb,
            "tmpfs_mb": policy.tmpfs_mb,
            "pids_max": policy.pids_max,
            "cpu_max": policy.cpu_max,
            "rlimit_as_mb": policy.rlimit_as_mb,
            "rlimit_cpu_s": policy.rlimit_cpu_s,
            "rlimit_fsize_mb": policy.rlimit_fsize_mb,
            "extra_ro_binds": [str(item) for item in policy.extra_ro_binds],
        },
        "features": features,
        "seccomp": {"enabled": False, "reason": "disabled by policy"},
        "cgroup": {"enabled": False, "reason": "disabled by policy"},
        "bwrap": {"version": _bwrap_version(), "status": {}},
        "cleanup": {"cgroup_removed": True, "leftover_pids": []},
    }

    def finish(error: str | None = None) -> dict:
        if error is not None:
            result["error"] = error
        result["duration_ms"] = round((time.monotonic() - started) * 1000, 3)
        return result

    try:
        _validate_policy(policy)
    except SandboxError as exc:
        return finish(str(exc))
    if not BWRAP:
        return finish("bwrap not found")
    if not runtime.is_dir():
        return finish(f"runtime not found: {runtime}")
    if not python.exists():
        return finish(f"python not found: {python}")
    if policy.script is not None and not policy.script.exists():
        return finish(f"script not found: {policy.script}")
    for path in policy.extra_ro_binds:
        if not path.exists():
            return finish(f"ro-bind path not found: {path}")

    cgroup: SandboxCgroup | None = None
    seccomp_file = None
    status_file = None
    process: subprocess.Popen | None = None
    try:
        if policy.seccomp:
            try:
                seccomp_file, result["seccomp"] = build_seccomp_profile(
                    policy.allow_spawn
                )
            except Exception as exc:  # noqa: BLE001 - optional ctypes backend.
                result["seccomp"] = {
                    "enabled": False,
                    "reason": f"seccomp setup failed: {exc}",
                }
            if seccomp_file is None:
                return finish(
                    "seccomp requested but unavailable: "
                    f"{result['seccomp'].get('reason')}; pass seccomp=False "
                    "(--no-seccomp) to run without it"
                )

        if policy.cgroup:
            base, cgroup_info = find_cgroup_base()
            if base is not None:
                candidate = SandboxCgroup(base, policy)
                try:
                    candidate.create()
                    cgroup = candidate
                except OSError as exc:
                    cgroup_info = {
                        "enabled": False,
                        "reason": f"cgroup creation failed: {exc}",
                        "path": str(candidate.path),
                    }
                    try:
                        candidate.path.rmdir()
                    except OSError:
                        pass
            result["cgroup"] = cgroup_info
            if cgroup is None:
                return finish(
                    "cgroup requested but unavailable: "
                    f"{cgroup_info.get('reason')}; pass cgroup=False "
                    "(--no-cgroup) to run with rlimits only"
                )

        # The fd must stay open until bwrap has written its final status line.
        status_file = tempfile.TemporaryFile(  # noqa: SIM115
            prefix="snugpy-bwrap-status-"
        )
        pass_fds = [status_file.fileno()]
        if seccomp_file is not None:
            pass_fds.append(seccomp_file.fileno())
        argv = build_bwrap_argv(
            policy,
            python,
            seccomp_file.fileno() if seccomp_file is not None else None,
            status_file.fileno(),
        )
        try:
            process = subprocess.Popen(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,
                close_fds=True,
                pass_fds=tuple(pass_fds),
                # Own process group, so killpg() on timeout reaches bwrap and
                # everything it forked, not the launcher's group.
                start_new_session=True,
                # The launcher is single-threaded here: output drain threads
                # start only after Popen returns.
                preexec_fn=_rlimit_preexec(cgroup, policy),  # noqa: PLW1509
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return finish(f"failed to start bwrap: {exc}")

        stdout_buffer = bytearray()
        stderr_buffer = bytearray()
        stdout_truncated = [False]
        stderr_truncated = [False]
        threads = [
            threading.Thread(
                target=_drain,
                args=(
                    process.stdout,
                    stdout_buffer,
                    stdout_truncated,
                    policy.max_output_bytes,
                ),
                daemon=True,
            ),
            threading.Thread(
                target=_drain,
                args=(
                    process.stderr,
                    stderr_buffer,
                    stderr_truncated,
                    policy.max_output_bytes,
                ),
                daemon=True,
            ),
        ]
        for thread in threads:
            thread.start()

        timed_out = False
        try:
            returncode = process.wait(timeout=policy.wall_timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_launcher(process, cgroup)
            try:
                returncode = process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                returncode = None
        # The payload is finished. Kill any descendants that outlived it before
        # joining the output drains, otherwise a background child holding the
        # stdout/stderr pipes would delay cleanup until the join timeout.
        if cgroup is not None:
            cgroup.kill()
        for thread in threads:
            thread.join(timeout=5)

        if cgroup is not None:
            result["cgroup"] = cgroup.snapshot()
            memory_events = result["cgroup"].get("memory_events", {})
            result["oom_killed"] = memory_events.get("oom_kill", 0) > 0

        result["bwrap"]["status"] = _read_bwrap_status(status_file)
        child_exit = result["bwrap"]["status"].get("exit-code")
        if child_exit is None:
            if returncode is None:
                child_exit = 128 + signal.SIGKILL
            elif returncode < 0:
                child_exit = 128 + (-returncode)
            else:
                child_exit = returncode
            if not timed_out:
                # bwrap reports exit-code only after the payload ran; a
                # missing value means bwrap failed during setup.
                result["error"] = (
                    f"bwrap exited {returncode} without starting the payload"
                )
        signal_number = child_exit - 128 if 128 < child_exit < 192 else None
        result.update(
            {
                "ok": child_exit == 0 and not timed_out and not result["error"],
                "timed_out": timed_out,
                "exit_code": child_exit,
                "signal": signal_number,
                "stdout": stdout_buffer.decode("utf-8", "replace"),
                "stderr": stderr_buffer.decode("utf-8", "replace"),
                "stdout_truncated": stdout_truncated[0],
                "stderr_truncated": stderr_truncated[0],
            }
        )
        return finish()
    except SandboxError as exc:
        return finish(str(exc))
    finally:
        # Runs on every path, including exceptions and KeyboardInterrupt.
        if process is not None:
            if process.poll() is None:
                _kill_launcher(process, cgroup)
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
            for stream in (process.stdout, process.stderr):
                if stream is not None:
                    stream.close()
        if cgroup is not None:
            cleanup = cgroup.cleanup()
            if result["cgroup"].get("enabled"):
                result["cgroup"]["cleanup"] = cleanup
            result["cleanup"] = {
                "cgroup_removed": cleanup["removed"],
                "leftover_pids": cleanup["leftover_pids"],
            }
        if status_file is not None:
            status_file.close()
        if seccomp_file is not None:
            seccomp_file.close()


def _parse_env(items: list[str]) -> tuple[tuple[str, str], ...]:
    env: list[tuple[str, str]] = []
    for item in items:
        key, separator, value = item.partition("=")
        if not separator or not key:
            raise argparse.ArgumentTypeError(f"--env expects KEY=VALUE: {item}")
        env.append((key, value))
    return tuple(env)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--runtime",
        type=Path,
        default=Path(os.environ["SNUGPY_HOME"])
        if os.environ.get("SNUGPY_HOME")
        else None,
        help="extracted SnugPy runtime (or SNUGPY_HOME)",
    )
    parser.add_argument("--python", type=Path, default=None)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--code", "-c", help="Python source to execute")
    source.add_argument(
        "--script", type=Path, help="script mounted at /sandbox/task.py"
    )
    parser.add_argument("--timeout", type=float, default=5.0, dest="wall_timeout_s")
    parser.add_argument("--memory-mb", type=int, default=256)
    parser.add_argument("--tmpfs-mb", type=int, default=64)
    parser.add_argument("--pids-max", type=int, default=64)
    parser.add_argument("--cpu-max", default="50000 100000")
    parser.add_argument("--rlimit-as-mb", type=int, default=1024)
    parser.add_argument("--rlimit-cpu", type=int, default=2)
    parser.add_argument("--rlimit-fsize-mb", type=int, default=8)
    parser.add_argument("--nofile", type=int, default=64)
    parser.add_argument("--network", choices=("none", "host"), default="none")
    spawn = parser.add_mutually_exclusive_group()
    spawn.add_argument(
        "--allow-spawn", dest="allow_spawn", action="store_true", default=True
    )
    spawn.add_argument("--no-spawn", dest="allow_spawn", action="store_false")
    parser.add_argument(
        "--no-seccomp",
        dest="seccomp",
        action="store_false",
        help="run without the seccomp layer (otherwise missing libseccomp is an error)",
    )
    parser.add_argument(
        "--no-cgroup",
        dest="cgroup",
        action="store_false",
        help="run with rlimits only (otherwise missing delegation is an error)",
    )

    parser.add_argument(
        "--ro-bind",
        action="append",
        type=Path,
        default=[],
        help="additional read-only bind, mounted at the same path (repeatable)",
    )
    parser.add_argument(
        "--env",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="additional environment variable (repeatable)",
    )
    parser.add_argument("--json", action="store_true", help="print the full result")
    parser.add_argument("--output", type=Path, help="write the full result as JSON")
    parser.add_argument(
        "--probe-features",
        action="store_true",
        help="print host feature detection and exit",
    )
    args = parser.parse_args(argv)

    if args.probe_features:
        print(json.dumps(detect_features(), indent=2, sort_keys=True))
        return 0
    if args.runtime is None:
        parser.error("--runtime or SNUGPY_HOME is required")
    if args.code is None and args.script is None:
        if sys.stdin.isatty():
            parser.error("one of --code, --script, or piped stdin is required")
        args.code = sys.stdin.read()
    policy = SandboxPolicy(
        runtime=args.runtime,
        python=args.python,
        code=args.code,
        script=args.script,
        wall_timeout_s=args.wall_timeout_s,
        memory_max_mb=args.memory_mb,
        tmpfs_mb=args.tmpfs_mb,
        pids_max=args.pids_max,
        cpu_max=args.cpu_max,
        rlimit_as_mb=args.rlimit_as_mb,
        rlimit_cpu_s=args.rlimit_cpu,
        rlimit_fsize_mb=args.rlimit_fsize_mb,
        rlimit_nofile=args.nofile,
        network=args.network,
        allow_spawn=args.allow_spawn,
        seccomp=args.seccomp,
        cgroup=args.cgroup,
        extra_ro_binds=tuple(args.ro_bind),
        env=SandboxPolicy.env + _parse_env(args.env),
    )
    result = run_sandbox(policy)
    payload = json.dumps(result, indent=2, sort_keys=True)
    if args.output:
        args.output.write_text(payload + "\n")
    if args.json:
        print(payload)
    else:
        if result["stdout"]:
            sys.stdout.write(result["stdout"])
            if not result["stdout"].endswith("\n"):
                sys.stdout.write("\n")
        if result["stderr"]:
            sys.stderr.write(result["stderr"])
        summary = (
            f"exit={result['exit_code']} signal={result['signal']} "
            f"timed_out={result['timed_out']} oom={result['oom_killed']} "
            f"duration_ms={result['duration_ms']}"
        )
        print(summary, file=sys.stderr)
    if result["error"]:
        print(f"error: {result['error']}", file=sys.stderr)
        return 2

    if result["timed_out"]:
        return 124
    if result["exit_code"] is None:
        return 1
    return min(result["exit_code"], 255)


if __name__ == "__main__":
    raise SystemExit(main())
