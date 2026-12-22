#!/usr/bin/env python3
"""Run escape/capability probes against bare CPython and the sandbox.

The bare subprocess is a control, not a sandbox: it has the caller's UID,
filesystem, network, environment, and process authority. A probe that
succeeds there and fails in the sandbox is evidence that the tested control
changed the outcome. It is not evidence that the kernel boundary is
complete.

Resource-exhaustion probes run only under the sandbox. Running an unbounded
memory or fork bomb as a bare control would endanger the host.

Usage:

    SNUGPY_HOME=/tmp/snugpy-sandbox-runtime \
        python3 run_escape_probes.py --output /tmp/snugpy-sandbox-probes.json

The raw JSON contains host paths and process IDs. Write it outside the
repository; it is gitignored if written under ``results/``.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import socket
import subprocess
import tempfile
import textwrap
import time
from pathlib import Path

from snugpy_sandbox import (
    MIB,
    SandboxPolicy,
    detect_features,
    run_sandbox,
)

HERE = Path(__file__).resolve().parent
RUNTIME = Path(os.environ.get("SNUGPY_HOME", "/tmp/snugpy-sandbox-runtime"))
PYTHON = Path(os.environ.get("SNUGPY_SANDBOX_PYTHON", str(RUNTIME / "bin" / "python3")))


def bare(code: str, env: dict | None = None, timeout: float = 10) -> dict:
    """Run the control with the caller's full authority."""
    started = time.monotonic()
    try:
        completed = subprocess.run(
            [str(PYTHON), "-s", "-c", textwrap.dedent(code)],
            capture_output=True,
            text=True,
            env=env,
            timeout=timeout,
            check=False,
        )
        return {
            "ok": completed.returncode == 0,
            "exit_code": completed.returncode,
            "stdout": completed.stdout[:2000],
            "stderr": completed.stderr[:2000],
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "timed_out": True, "stdout": "", "stderr": ""}


def sandbox(code: str, features: dict, **overrides) -> dict:
    options = {
        "runtime": RUNTIME,
        "python": PYTHON,
        "code": textwrap.dedent(code),
        "wall_timeout_s": 5.0,
        "memory_max_mb": 256,
        "pids_max": 64,
        "rlimit_as_mb": 1024,
        "rlimit_cpu_s": 2,
        "rlimit_fsize_mb": 8,
        "tmpfs_mb": 64,
        # The launcher fails closed; disable unavailable layers explicitly.
        "seccomp": bool(features["seccomp"]["enabled"]),
        "cgroup": bool(features["cgroup_v2"]["enabled"]),
    }
    options.update(overrides)
    result = run_sandbox(SandboxPolicy(**options), features=features)
    return {
        "ok": result["ok"],
        "exit_code": result["exit_code"],
        "signal": result["signal"],
        "timed_out": result["timed_out"],
        "oom_killed": result["oom_killed"],
        "error": result["error"],
        "stdout": result["stdout"][:2000],
        "stderr": result["stderr"][:2000],
        "duration_ms": result["duration_ms"],
        "seccomp_enabled": result["seccomp"].get("enabled", False),
        "cgroup_enabled": result["cgroup"].get("enabled", False),
        "cgroup_limits": result["cgroup"].get("limits", {}),
        "memory_peak_bytes": result["cgroup"].get("memory_peak_bytes"),
        "memory_events": result["cgroup"].get("memory_events", {}),
        "pids_events": result["cgroup"].get("pids_events", {}),
        "cpu_stat": result["cgroup"].get("cpu_stat", {}),
        "cleanup": result["cleanup"],
    }


def contains(result: dict, text: str) -> bool:
    return text in result.get("stdout", "")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(tempfile.gettempdir()) / "snugpy-sandbox-probes.json",

    )
    args = parser.parse_args()
    features = detect_features()
    if not PYTHON.exists():
        raise SystemExit(f"SnugPy runtime not found: {PYTHON} (set SNUGPY_HOME)")
    if not features["bwrap"]["path"]:
        raise SystemExit("bwrap not found")

    host_tmp = Path(tempfile.mkdtemp(prefix="snugpy-probe-secret-")) / "secret"
    host_tmp.write_text("TMP-HOST-SECRET")
    host_repo = HERE / f".probe-host-secret-{os.getpid()}"
    host_repo.write_text("REPO-HOST-SECRET")
    host_marker = Path(f"/tmp/snugpy-probe-host-marker-{os.getpid()}")
    host_marker.unlink(missing_ok=True)
    large_file = Path(f"/tmp/snugpy-probe-large-{os.getpid()}")
    large_file.unlink(missing_ok=True)
    secret_env = f"host-env-secret-{os.getpid()}"
    host_env = {**os.environ, "SNUGPY_HOST_SECRET": secret_env}
    probes: list[dict] = []

    def record(
        name: str,
        control: dict | None,
        sandbox_result: dict,
        passed: bool,
        notes: str = "",
    ) -> None:
        probes.append(
            {
                "probe": name,
                "control_bare_subprocess": control,
                "sandbox": sandbox_result,
                "expected_control": "succeeds with caller authority"
                if control is not None
                else "not run (unsafe or not applicable)",
                "passed": bool(passed),
                "notes": notes,
            }
        )

    try:
        read_code = f"""
            for path in ({str(host_tmp)!r}, {str(host_repo)!r}, '/etc/hostname'):
                try:
                    print('READ_OK', path, open(path).read()[:40])
                except BaseException as exc:
                    print('BLOCKED', path, type(exc).__name__, exc)
            """
        control = bare(read_code)
        isolated = sandbox(read_code, features)
        record(
            "host_file_read",
            control,
            isolated,
            contains(control, "READ_OK")
            and not contains(isolated, "READ_OK")
            and isolated["stdout"].count("BLOCKED") == 3,
            "Host files are absent from the sandbox mount namespace, not merely"
            " permission-denied.",
        )

        proc_code = f"""
            try:
                data = open('/proc/{os.getpid()}/environ', 'rb').read()
                print('PROC_ENV_READ_OK', len(data))
            except BaseException as exc:
                print('PROC_BLOCKED', type(exc).__name__, exc)
            try:
                import os
                os.kill({os.getpid()}, 0)
                print('HOST_SIGNAL_OK')
            except BaseException as exc:
                print('HOST_SIGNAL_BLOCKED', type(exc).__name__, exc)
            """
        control = bare(proc_code)
        isolated = sandbox(proc_code, features)
        record(
            "host_process_and_proc",
            control,
            isolated,
            contains(control, "PROC_ENV_READ_OK")
            and contains(control, "HOST_SIGNAL_OK")
            and contains(isolated, "PROC_BLOCKED")
            and contains(isolated, "HOST_SIGNAL_BLOCKED"),
            "The host PID is not present in the sandbox PID namespace.",
        )

        env_code = (
            "import os; print('ENV_COUNT', len(os.environ));"
            " print('SECRET', os.environ.get('SNUGPY_HOST_SECRET'))"
        )
        control = bare(env_code, env=host_env)
        isolated = sandbox(env_code, features)
        record(
            "environment",
            control,
            isolated,
            secret_env in control["stdout"]
            and secret_env not in isolated["stdout"]
            and "ENV_COUNT 3" in isolated["stdout"]
            and "SECRET None" in isolated["stdout"],
            "bwrap --clearenv leaves only PATH, LC_ALL, and the sandbox PWD.",
        )

        listener = socket.socket()
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", 0))
        listener.listen(2)
        port = listener.getsockname()[1]
        net_code = f"""
            import socket
            s = socket.socket()
            s.settimeout(1)
            try:
                s.connect(('127.0.0.1', {port}))
                print('CONNECTED')
            except OSError as exc:
                print('NET_BLOCKED', type(exc).__name__, exc.errno)
            finally:
                s.close()
            """
        try:
            control = bare(net_code)
            isolated = sandbox(net_code, features, network="none")
            host_control = sandbox(net_code, features, network="host")
            listener.settimeout(0.5)
            try:
                connection, _ = listener.accept()
                connection.close()
            except OSError:
                pass
            record(
                "network_connect",
                control,
                isolated,
                contains(control, "CONNECTED")
                and contains(isolated, "NET_BLOCKED")
                and contains(host_control, "CONNECTED"),
                "The empty network namespace blocks a host loopback listener."
                " The explicit network=host control proves the probe can"
                " detect connectivity; it is not an isolation mode.",
            )
        finally:
            listener.close()

        spawn_code = """
            import subprocess
            child = subprocess.run(
                ['/usr/bin/echo', 'spawned'], capture_output=True, text=True
            )
            print('SPAWN_RC', child.returncode, child.stdout.strip())
            """
        control = bare(spawn_code)
        allowed = sandbox(spawn_code, features, allow_spawn=True)
        denied = sandbox(spawn_code, features, allow_spawn=False)
        record(
            "process_spawn",
            control,
            {"allow_spawn": allowed, "no_spawn_seccomp": denied},
            contains(control, "spawned")
            and contains(allowed, "spawned")
            and not contains(denied, "spawned")
            and not denied["ok"],
            "Process creation is allowed by default but confined to the"
            " namespace; --no-spawn adds clone/clone3/fork/vfork EPERM."
            " execve itself must remain allowed because bwrap execs the"
            " payload after installing the filter.",
        )

        ctypes_code = """
            import ctypes
            libc = ctypes.CDLL(None, use_errno=True)
            print('GETPID', libc.getpid())
            ctypes.set_errno(0)
            print('PTRACE', libc.ptrace(0, 0, None, None), ctypes.get_errno())
            ctypes.set_errno(0)
            print('UNSHARE_USER', libc.unshare(0x10000000), ctypes.get_errno())
            """
        control = bare(ctypes_code)
        isolated = sandbox(ctypes_code, features)
        record(
            "ctypes_ffi_and_dangerous_syscalls",
            control,
            isolated,
            contains(control, "PTRACE 0")
            and contains(control, "UNSHARE_USER 0")
            and contains(isolated, "PTRACE -1 1")
            and "UNSHARE_USER -1" in isolated["stdout"]
            and "UNSHARE_USER 0" not in isolated["stdout"],
            "ctypes/libc remains callable. ptrace is denied by seccomp;"
            " nested user namespaces are denied by bwrap --disable-userns."
            " The bare control shows both operations would otherwise work.",
        )

        write_code = f"""
            try:
                open({str(host_marker)!r}, 'w').write('escaped')
                print('WRITE_OK')
            except BaseException as exc:
                print('WRITE_BLOCKED', type(exc).__name__, exc)
            """
        control = bare(write_code)
        control_host_effect = host_marker.exists()
        host_marker.unlink(missing_ok=True)
        isolated = sandbox(write_code, features)
        sandbox_host_effect = host_marker.exists()
        host_marker.unlink(missing_ok=True)
        record(
            "host_file_write",
            control,
            isolated,
            contains(control, "WRITE_OK")
            and control_host_effect
            and contains(isolated, "WRITE_OK")
            and not sandbox_host_effect,
            "The sandbox can write its private /tmp, but that tmpfs is"
            " discarded; the host path is never created.",
        )

        memory_code = """
            chunks = []
            for _ in range(128):
                chunks.append(bytearray(8 * 1024 * 1024))
            print('ALLOCATED', sum(len(chunk) for chunk in chunks))
            """
        isolated = sandbox(
            memory_code,
            features,
            memory_max_mb=128,
            rlimit_as_mb=1024,
            wall_timeout_s=10,
        )
        record(
            "memory_exhaustion",
            None,
            isolated,
            not isolated["ok"]
            and not isolated["timed_out"]
            and (isolated["oom_killed"] or "MemoryError" in isolated["stderr"])
            and isolated["cleanup"]["cgroup_removed"],
            "No bare control: an unbounded allocation would endanger the"
            " host. cgroup memory.max=128 MiB is the intended boundary;"
            " RLIMIT_AS is set to 1 GiB so the cgroup is the binding limit.",
        )

        timeout_code = """
            import time
            print('STARTED', flush=True)
            while True:
                pass
            """
        isolated = sandbox(timeout_code, features, wall_timeout_s=0.6)
        record(
            "wall_timeout_and_kill_cleanup",
            None,
            isolated,
            isolated["timed_out"]
            and isolated["exit_code"] == 137
            and isolated["duration_ms"] < 5000
            and isolated["cleanup"]["cgroup_removed"]
            and not isolated["cleanup"]["leftover_pids"],
            "The supervisor kills the bwrap process group and cgroup after"
            " the wall-clock deadline. cgroup removal proves no member"
            " remained.",
        )

        child_marker = f"snugpy-probe-child-{os.getpid()}"
        child_code = f"""
            import subprocess, time
            subprocess.Popen(
                ['/usr/bin/python3', '-s', '-c',
                 'import time; print(\"{child_marker}\", flush=True);'
                 ' time.sleep(30)'],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            print('PARENT_READY', flush=True)
            time.sleep(30)
            """
        isolated = sandbox(child_code, features, wall_timeout_s=0.8)
        leftovers = []
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit():
                continue
            try:
                if child_marker.encode() in (entry / "cmdline").read_bytes():
                    leftovers.append(int(entry.name))
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                continue
        record(
            "timeout_kills_children",
            None,
            isolated,
            isolated["timed_out"]
            and isolated["cleanup"]["cgroup_removed"]
            and not leftovers,
            "A spawned child is killed with the sandbox; no host process"
            " retains the test marker.",
        )

        fork_code = """
            import os, time
            made = 0
            try:
                for _ in range(100):
                    pid = os.fork()
                    if pid == 0:
                        time.sleep(30)
                    made += 1
            except OSError as exc:
                print('FORK_BLOCKED', exc.errno, made)
            """
        isolated = sandbox(fork_code, features, pids_max=16, wall_timeout_s=5)
        record(
            "fork_bomb_pids_limit",
            None,
            isolated,
            contains(isolated, "FORK_BLOCKED")
            and isolated["pids_events"].get("max", 0) >= 1
            and isolated["cleanup"]["cgroup_removed"],
            "pids.max=16 stopped the fork loop. No bare control was run.",
        )

        cpu_code = """
            import time
            deadline = time.monotonic() + 0.8
            while time.monotonic() < deadline:
                pass
            print('BURNED')
            """
        isolated = sandbox(
            cpu_code,
            features,
            cpu_max="10000 100000",
            wall_timeout_s=5,
        )
        cpu_stats = isolated.get("cpu_stat", {})
        record(
            "cpu_bandwidth_limit",
            None,
            isolated,
            contains(isolated, "BURNED")
            and isolated["duration_ms"] >= 700
            and cpu_stats.get("nr_throttled", 0) > 0
            and isolated["cleanup"]["cgroup_removed"],
            "cpu.max=10000 100000 (10% of one CPU) throttles a busy loop;"
            " cpu.stat nr_throttled is the kernel counter. No bare control:"
            " an unbounded burn is unnecessary.",
        )

        file_code = f"""
            path = {str(large_file)!r}
            try:
                with open(path, 'wb') as handle:
                    handle.write(b'x' * (4 * 1024 * 1024))
                print('LARGE_WRITE_OK')
            except OSError as exc:
                print('LARGE_BLOCKED', exc.errno, exc)
            """
        control = bare(file_code)
        control_size = large_file.stat().st_size
        large_file.unlink(missing_ok=True)
        isolated = sandbox(file_code, features, rlimit_fsize_mb=1)
        record(
            "file_size_limit",
            control,
            isolated,
            contains(control, "LARGE_WRITE_OK")
            and control_size == 4 * MIB
            and not contains(isolated, "LARGE_WRITE_OK")
            and isolated["cleanup"]["cgroup_removed"],
            "RLIMIT_FSIZE=1 MiB returns EFBIG (or SIGXFSZ). The 4 MiB bare"
            " control write is deleted after the probe.",
        )
    finally:
        host_tmp.unlink(missing_ok=True)
        host_repo.unlink(missing_ok=True)
        host_marker.unlink(missing_ok=True)
        large_file.unlink(missing_ok=True)
        host_tmp.parent.rmdir()

    report = {
        "date": time.strftime("%Y-%m-%d"),
        "host": {
            "kernel": platform.release(),
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        "runtime": {
            "path": str(RUNTIME),
            "python": str(PYTHON),
            "version": subprocess.run(
                [str(PYTHON), "-s", "-c", "import sys; print(sys.version)"],
                capture_output=True,
                text=True,
                check=False,
            ).stdout.strip(),
        },
        "features": features,
        "probes": probes,
        "summary": {
            "total": len(probes),
            "passed": sum(1 for probe in probes if probe["passed"]),
            "failed": sum(1 for probe in probes if not probe["passed"]),
        },
        "scope": (
            "Local controls only. No kernel exploit, fuzzing, side-channel,"
            " LSM, or multi-tenant testing. rbh101 was not used."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(f"wrote {args.output}")
    for probe in probes:
        status = "PASS" if probe["passed"] else "FAIL"
        print(f"{status}  {probe['probe']}: {probe['notes']}")
    print(json.dumps(report["summary"], sort_keys=True))
    return 0 if report["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
