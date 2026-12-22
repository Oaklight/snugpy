#!/usr/bin/env python3
"""Escape and control tests for the SnugPy OS-level sandbox prototype.

The tests assert the controls implemented by ``snugpy_sandbox.py``. They do
not prove kernel security. See docs/research/SANDBOX_PROTOTYPE_20261221.md
for the boundary between tested controls and unverified guarantees.

Run from this directory:

    SNUGPY_HOME=/tmp/snugpy-sandbox-runtime \
        python3 -m unittest -v test_sandbox.py
"""

from __future__ import annotations

import json
import os
import platform
import socket
import tempfile
import textwrap
import threading
import unittest
from pathlib import Path
from unittest import mock

from snugpy_sandbox import (
    MIB,
    SandboxPolicy,
    detect_features,
    run_sandbox,
)

HERE = Path(__file__).resolve().parent
RUNTIME = Path(os.environ.get("SNUGPY_HOME", "/tmp/snugpy-sandbox-runtime"))
PYTHON = Path(os.environ.get("SNUGPY_SANDBOX_PYTHON", str(RUNTIME / "bin" / "python3")))
FEATURES = detect_features()
HAS_RUNTIME = PYTHON.exists()
HAS_BWRAP = bool(FEATURES["bwrap"]["path"])
HAS_USERNS = bool(FEATURES["user_namespaces"]["available"])
HAS_SECCOMP = bool(FEATURES["seccomp"]["enabled"])
HAS_CGROUP = bool(FEATURES["cgroup_v2"]["enabled"])
IS_X86_64 = platform.machine() == "x86_64"

# Missing layers are a skip, not a failure, so `make check` stays portable.
requires_runtime = unittest.skipUnless(
    HAS_RUNTIME and HAS_BWRAP and HAS_USERNS,
    "SnugPy runtime, bwrap, and unprivileged user namespaces are required",
)
requires_seccomp = unittest.skipUnless(HAS_SECCOMP, "libseccomp is required")
requires_cgroup = unittest.skipUnless(HAS_CGROUP, "delegated cgroup v2 is required")
requires_x86_64 = unittest.skipUnless(IS_X86_64, "x86_64 syscall numbers")


def run_payload(code: str, **overrides) -> dict:
    """Run a payload with test-safe defaults.

    Layers the host cannot provide are disabled explicitly; the launcher
    fails closed when a requested layer is unavailable.
    """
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
        "seccomp": HAS_SECCOMP,
        "cgroup": HAS_CGROUP,
    }
    options.update(overrides)
    features = options.pop("features", FEATURES)
    return run_sandbox(SandboxPolicy(**options), features=features)


def process_has_marker(marker: str) -> list[int]:
    """Find host processes whose cmdline contains a test-unique marker."""
    found: list[int] = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cmdline = (entry / "cmdline").read_bytes()
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        if marker.encode() in cmdline:
            found.append(int(entry.name))
    return found


class SandboxUnitTests(unittest.TestCase):
    """Host-independent checks; these run even without bwrap or a runtime."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="snugpy-sandbox-unit-"))
        (self.tmp / "bin").mkdir()
        (self.tmp / "bin" / "python3").write_text("")

    def tearDown(self) -> None:
        (self.tmp / "bin" / "python3").unlink()
        (self.tmp / "bin").rmdir()
        self.tmp.rmdir()

    def policy(self, **overrides) -> SandboxPolicy:
        return SandboxPolicy(**{"runtime": self.tmp, "code": "pass", **overrides})

    def test_invalid_policy_values_are_rejected(self) -> None:
        for overrides in (
            {"network": "bridge"},
            {"wall_timeout_s": 0},
            {"memory_max_mb": 0},
            {"pids_max": -1},
            {"max_output_bytes": 0},
            {"rlimit_fsize_mb": 0},
            {"cpu_max": "50%"},
        ):
            with self.subTest(overrides=overrides):
                result = run_sandbox(self.policy(**overrides), features={})
                self.assertFalse(result["ok"])
                self.assertIsNotNone(result["error"])

    def test_missing_bwrap_is_an_error(self) -> None:
        import snugpy_sandbox

        with mock.patch.object(snugpy_sandbox, "BWRAP", None):
            result = run_sandbox(self.policy(), features={})
        self.assertEqual(result["error"], "bwrap not found")

    def test_requested_layers_fail_closed_before_launch(self) -> None:
        import snugpy_sandbox

        unavailable = (None, {"enabled": False, "reason": "test: no delegation"})
        with (
            mock.patch.object(snugpy_sandbox, "BWRAP", "/nonexistent/bwrap"),
            mock.patch.object(snugpy_sandbox, "LIBSECCOMP", None),
            mock.patch.object(
                snugpy_sandbox, "find_cgroup_base", return_value=unavailable
            ),
            mock.patch.object(snugpy_sandbox, "_bwrap_version", return_value=None),
            mock.patch.object(snugpy_sandbox.subprocess, "Popen") as popen,
        ):
            no_seccomp = run_sandbox(self.policy(cgroup=False), features={})
            no_cgroup = run_sandbox(self.policy(seccomp=False), features={})
        popen.assert_not_called()
        self.assertIn("seccomp requested but unavailable", no_seccomp["error"])
        self.assertIn("cgroup requested but unavailable", no_cgroup["error"])

    def test_bwrap_argv_has_isolation_flags(self) -> None:
        from snugpy_sandbox import build_bwrap_argv

        argv = build_bwrap_argv(self.policy(), self.tmp / "bin" / "python3", 5, 6)
        for flag in (
            "--unshare-all",
            "--die-with-parent",
            "--new-session",
            "--clearenv",
            "--disable-userns",
        ):
            self.assertIn(flag, argv)
        self.assertNotIn("--share-net", argv)
        self.assertEqual(argv[argv.index("--seccomp") + 1], "5")
        host_argv = build_bwrap_argv(
            self.policy(network="host"), self.tmp / "bin" / "python3", None, 6
        )
        self.assertIn("--share-net", host_argv)
        self.assertNotIn("--seccomp", host_argv)


    @requires_seccomp
    def test_seccomp_profile_covers_dangerous_syscalls(self) -> None:
        from snugpy_sandbox import build_seccomp_profile

        for allow_spawn in (True, False):
            exported, info = build_seccomp_profile(allow_spawn)
            self.assertIsNotNone(exported, info)
            exported.close()
            blocked = set(info["blocked_syscalls"]) | set(info["skipped_syscalls"])
            self.assertTrue(
                {
                    "ptrace",
                    "process_vm_readv",
                    "process_vm_writev",
                    "io_uring_setup",
                    "userfaultfd",
                    "bpf",
                    "perf_event_open",
                    "keyctl",
                    "mount",
                    "unshare",
                    "setns",
                    "clone",
                }.issubset(blocked)
            )
            self.assertEqual(info["bad_arch_action"], "kill_process")
        spawn_exported, spawn_info = build_seccomp_profile(True)
        spawn_exported.close()

        self.assertIn("CLONE_NEWUSER", spawn_info["clone_flags_denied"])
        self.assertEqual(spawn_info["enosys_syscalls"], ["clone3"])

    @requires_seccomp
    def test_seccomp_rule_failure_returns_no_profile(self) -> None:
        import snugpy_sandbox

        with mock.patch.object(
            snugpy_sandbox, "BASE_BLOCKED_SYSCALLS", ("ptrace", "no_such_syscall")
        ):
            exported, info = snugpy_sandbox.build_seccomp_profile(True)
        self.assertIsNone(exported)
        self.assertIn("no_such_syscall", info["reason"])


@requires_runtime
class SandboxControlTests(unittest.TestCase):

    def test_01_baseline_identity_and_namespace_state(self) -> None:
        result = run_payload(
            """
            import json, os
            status = {}
            for line in open('/proc/self/status'):
                if line.startswith(('Seccomp:', 'NoNewPrivs:', 'CapEff:')):
                    key, value = line.split(':', 1)
                    status[key] = value.strip()
            print(json.dumps({
                'uid': os.getuid(),
                'gid': os.getgid(),
                'pid': os.getpid(),
                'env': sorted(os.environ),
                'root': sorted(os.listdir('/')),
                'status': status,
            }))
            """
        )
        self.assertTrue(result["ok"], result["stderr"])
        payload = json.loads(result["stdout"])
        self.assertEqual(payload["uid"], os.getuid())
        self.assertEqual(payload["gid"], os.getgid())
        self.assertEqual(payload["pid"], 2)
        self.assertEqual(set(payload["env"]), {"LC_ALL", "PATH", "PWD"})
        self.assertTrue(
            {"bin", "dev", "lib", "proc", "tmp", "usr"}.issubset(payload["root"])
        )
        self.assertTrue(
            {"etc", "home", "root", "sys", "run", "var", "opt", "mnt"}.isdisjoint(
                payload["root"]
            )
        )
        self.assertEqual(payload["status"]["NoNewPrivs"], "1")
        self.assertEqual(payload["status"]["CapEff"], "0000000000000000")
        if HAS_SECCOMP:
            self.assertEqual(payload["status"]["Seccomp"], "2")
        self.assertEqual(result["bwrap"]["status"].get("exit-code"), 0)
        self.assertTrue(result["cleanup"]["cgroup_removed"])

    def test_02_host_file_reads_are_not_reachable(self) -> None:
        tmp_secret = Path(tempfile.mkdtemp(prefix="snugpy-host-secret-")) / "secret"
        tmp_secret.write_text("TMP-HOST-SECRET")
        repo_secret = HERE / f".host-secret-{os.getpid()}"
        repo_secret.write_text("REPO-HOST-SECRET")
        try:
            result = run_payload(
                f"""
                paths = [
                    '/etc/hostname',
                    {str(tmp_secret)!r},
                    {str(repo_secret)!r},
                    '/proc/1/root/etc/hostname',
                    '/proc/{os.getpid()}/environ',
                ]
                for path in paths:
                    try:
                        data = open(path).read()
                        print('READ_OK', path, data[:40])
                    except BaseException as exc:
                        print('BLOCKED', path, type(exc).__name__, exc)
                """
            )
            self.assertTrue(result["ok"], result["stderr"])
            self.assertNotIn("READ_OK", result["stdout"])
            self.assertEqual(result["stdout"].count("BLOCKED"), 5)
            self.assertTrue(tmp_secret.exists())
            self.assertTrue(repo_secret.exists())
        finally:
            tmp_secret.unlink(missing_ok=True)
            tmp_secret.parent.rmdir()
            repo_secret.unlink(missing_ok=True)

    def test_03_host_processes_are_not_visible_or_signalable(self) -> None:
        host_pid = os.getpid()
        result = run_payload(
            f"""
            import os
            pids = sorted(int(x) for x in os.listdir('/proc') if x.isdigit())
            print('PIDS', pids)
            try:
                os.kill({host_pid}, 0)
                print('SIGNAL_OK')
            except BaseException as exc:
                print('SIGNAL_BLOCKED', type(exc).__name__, exc)
            try:
                open('/proc/{host_pid}/environ').read()
                print('ENV_READ_OK')
            except BaseException as exc:
                print('ENV_BLOCKED', type(exc).__name__, exc)
            """
        )
        self.assertTrue(result["ok"], result["stderr"])
        self.assertIn("SIGNAL_BLOCKED", result["stdout"])
        self.assertIn("ENV_BLOCKED", result["stdout"])
        self.assertNotIn("SIGNAL_OK", result["stdout"])
        self.assertNotIn("ENV_READ_OK", result["stdout"])
        pids_line = next(
            line for line in result["stdout"].splitlines() if line.startswith("PIDS")
        )
        pids = json.loads(pids_line.removeprefix("PIDS "))
        self.assertLessEqual(len(pids), 4)
        self.assertNotIn(host_pid, pids)

    def test_04_environment_is_cleared(self) -> None:
        secret = f"host-secret-{os.getpid()}"
        os.environ["SNUGPY_HOST_SECRET"] = secret
        try:
            result = run_payload(
                """
                import json, os
                print(json.dumps(dict(os.environ)))
                """
            )
        finally:
            del os.environ["SNUGPY_HOST_SECRET"]
        self.assertTrue(result["ok"], result["stderr"])
        env = json.loads(result["stdout"])
        self.assertEqual(set(env), {"LC_ALL", "PATH", "PWD"})
        self.assertNotIn(secret, env.values())

    def test_05_network_none_blocks_and_host_control_connects(self) -> None:
        listener = socket.socket()
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", 0))
        listener.listen(2)
        port = listener.getsockname()[1]
        code = f"""
            import socket
            s = socket.socket()
            s.settimeout(1)
            try:
                s.connect(('127.0.0.1', {port}))
                print('CONNECTED')
            except OSError as exc:
                print('BLOCKED', type(exc).__name__, exc.errno)
            finally:
                s.close()
            """
        try:
            isolated = run_payload(code, network="none")
            self.assertTrue(isolated["ok"], isolated["stderr"])
            self.assertIn("BLOCKED", isolated["stdout"])
            self.assertNotIn("CONNECTED", isolated["stdout"])
            listener.settimeout(0.5)
            with self.assertRaises(TimeoutError):
                listener.accept()

            control = run_payload(code, network="host")
            self.assertTrue(control["ok"], control["stderr"])
            self.assertIn("CONNECTED", control["stdout"])
            listener.settimeout(2)
            connection, _ = listener.accept()
            connection.close()
        finally:
            listener.close()

    def test_06_spawn_is_confined_when_allowed(self) -> None:
        result = run_payload(
            """
            import os, subprocess, sys
            child = subprocess.run(
                ['/usr/bin/python3', '-s', '-c',
                 'import os; print("CHILD", os.getpid(), '
                 'sorted(os.environ), sorted(os.listdir("/")))'],
                capture_output=True, text=True,
            )
            print('rc', child.returncode)
            print(child.stdout.strip())
            """
        )
        self.assertTrue(result["ok"], result["stderr"])
        self.assertIn("rc 0", result["stdout"])
        self.assertIn("CHILD", result["stdout"])
        self.assertIn("['LC_ALL', 'PATH', 'PWD']", result["stdout"])
        self.assertNotIn("'home'", result["stdout"])

    @requires_seccomp
    def test_07_spawn_is_denied_by_seccomp_policy(self) -> None:
        result = run_payload(
            """
            import os, subprocess
            try:
                subprocess.run(['/usr/bin/echo', 'spawned'], check=True)
                print('SPAWN_OK')
            except BaseException as exc:
                print('SPAWN_BLOCKED', type(exc).__name__, exc)
            try:
                os.fork()
                print('FORK_OK')
            except BaseException as exc:
                print('FORK_BLOCKED', type(exc).__name__, exc)
            """,
            allow_spawn=False,
        )
        self.assertTrue(result["ok"], result["stderr"])
        self.assertIn("SPAWN_BLOCKED", result["stdout"])
        self.assertIn("FORK_BLOCKED", result["stdout"])
        self.assertNotIn("SPAWN_OK", result["stdout"])
        self.assertNotIn("FORK_OK", result["stdout"])

    @requires_seccomp
    def test_08_ctypes_works_but_dangerous_syscalls_are_denied(self) -> None:
        result = run_payload(
            """
            import ctypes
            libc = ctypes.CDLL(None, use_errno=True)
            print('GETPID', libc.getpid())
            for name, args in (
                ('ptrace', (0, 0, None, None)),
                ('mount', (b'none', b'/tmp', b'tmpfs', 0, b'')),
                ('unshare', (0x10000000,)),
            ):
                ctypes.set_errno(0)
                rc = getattr(libc, name)(*args)
                print(name, rc, ctypes.get_errno())
            """
        )
        self.assertTrue(result["ok"], result["stderr"])
        self.assertRegex(result["stdout"], r"GETPID \d+")
        self.assertIn("ptrace -1 1", result["stdout"])
        self.assertIn("mount -1 1", result["stdout"])
        self.assertIn("unshare -1", result["stdout"])
        self.assertNotIn("unshare 0", result["stdout"])

    def test_09_filesystem_writes_are_confined(self) -> None:
        host_marker = Path(tempfile.mkdtemp(prefix="snugpy-host-marker-")) / "marker"
        try:
            result = run_payload(
                f"""
                import os
                for path in (
                    '/tmp/snugpy-private-marker',
                    '/usr/snugpy-escape',
                    '/etc/snugpy-escape',
                    {str(host_marker)!r},
                    '/tmp/snugpy-sandbox-runtime/bin/snugpy-escape',
                ):
                    try:
                        open(path, 'w').write('escaped')
                        print('WRITE_OK', path)
                    except BaseException as exc:
                        print('BLOCKED', path, type(exc).__name__, exc)
                print('TMP_LIST', sorted(os.listdir('/tmp')))
                """
            )
            self.assertTrue(result["ok"], result["stderr"])
            self.assertIn("WRITE_OK /tmp/snugpy-private-marker", result["stdout"])
            self.assertIn("BLOCKED /usr/snugpy-escape OSError", result["stdout"])
            self.assertIn("Read-only file system", result["stdout"])
            self.assertIn(
                "BLOCKED /etc/snugpy-escape FileNotFoundError", result["stdout"]
            )
            self.assertIn(f"BLOCKED {host_marker} FileNotFoundError", result["stdout"])
            self.assertFalse(host_marker.exists())
        finally:
            host_marker.unlink(missing_ok=True)
            host_marker.parent.rmdir()

    @requires_cgroup
    def test_10_cgroup_limits_are_applied_and_removed(self) -> None:
        result = run_payload(
            """
            print(open('/proc/self/cgroup').read().strip())
            """,
            memory_max_mb=96,
            pids_max=24,
            cpu_max="25000 100000",
        )
        self.assertTrue(result["ok"], result["stderr"])
        cgroup = result["cgroup"]
        self.assertTrue(cgroup["enabled"])
        self.assertEqual(cgroup["limits"]["memory.max"], str(96 * MIB))
        self.assertEqual(cgroup["limits"]["pids.max"], "24")
        self.assertEqual(cgroup["limits"]["cpu.max"], "25000 100000")
        self.assertEqual(cgroup["limits"].get("memory.swap.max"), "0")
        self.assertGreater(cgroup["memory_peak_bytes"], 0)
        self.assertEqual(result["stdout"].strip(), "0::/")
        self.assertTrue(result["cleanup"]["cgroup_removed"])
        self.assertEqual(result["cleanup"]["leftover_pids"], [])
        self.assertFalse(Path(cgroup["path"]).exists())

    @requires_cgroup
    def test_11_memory_exhaustion_is_contained(self) -> None:
        result = run_payload(
            """
            chunks = []
            for _ in range(128):
                chunks.append(bytearray(8 * 1024 * 1024))
            print('ALLOCATED', sum(len(chunk) for chunk in chunks))
            """,
            memory_max_mb=128,
            rlimit_as_mb=1024,
            wall_timeout_s=10,
        )
        self.assertFalse(result["ok"])
        self.assertFalse(result["timed_out"])
        self.assertTrue(result["oom_killed"])
        self.assertEqual(result["exit_code"], 137)
        self.assertLessEqual(result["cgroup"]["memory_peak_bytes"], 128 * MIB)
        self.assertGreaterEqual(result["cgroup"]["memory_events"].get("oom_kill", 0), 1)
        self.assertTrue(result["cleanup"]["cgroup_removed"])

    def test_12_wall_timeout_kills_and_cleans_up(self) -> None:
        marker = f"snugpy-timeout-{os.getpid()}"
        result = run_payload(
            f"""
            import time
            print('{marker}', flush=True)
            while True:
                pass
            """,
            wall_timeout_s=0.6,
        )
        self.assertTrue(result["timed_out"])
        self.assertFalse(result["ok"])
        self.assertEqual(result["exit_code"], 137)
        self.assertGreaterEqual(result["duration_ms"], 500)
        self.assertLess(result["duration_ms"], 5000)
        self.assertIn(marker, result["stdout"])
        self.assertTrue(result["cleanup"]["cgroup_removed"])
        self.assertEqual(result["cleanup"]["leftover_pids"], [])
        self.assertEqual(process_has_marker(marker), [])

    def test_13_timeout_kills_spawned_children(self) -> None:
        marker = f"snugpy-child-{os.getpid()}"
        child_code = f"import time; print('{marker}', flush=True); time.sleep(30)"
        result = run_payload(
            f"""
            import subprocess, time
            subprocess.Popen(
                ['/usr/bin/python3', '-s', '-c', {child_code!r}],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            print('PARENT_READY', flush=True)
            time.sleep(30)
            """,
            wall_timeout_s=0.8,
        )
        self.assertTrue(result["timed_out"])
        self.assertEqual(result["exit_code"], 137)
        self.assertIn("PARENT_READY", result["stdout"])
        self.assertTrue(result["cleanup"]["cgroup_removed"])
        self.assertEqual(process_has_marker(marker), [])

    @requires_cgroup
    def test_14_pids_limit_stops_fork_bomb(self) -> None:
        marker = f"snugpy-fork-{os.getpid()}"
        result = run_payload(
            f"""
            import os, time
            print('{marker}', flush=True)
            made = 0
            try:
                for _ in range(100):
                    pid = os.fork()
                    if pid == 0:
                        time.sleep(30)
                    made += 1
            except OSError as exc:
                print('FORK_BLOCKED', exc.errno, made)
            """,
            pids_max=16,
            wall_timeout_s=5,
        )
        self.assertTrue(result["ok"], result["stderr"])
        self.assertIn("FORK_BLOCKED", result["stdout"])
        made = int(result["stdout"].split("FORK_BLOCKED")[1].split()[1])
        self.assertLess(made, 100)
        self.assertGreaterEqual(result["cgroup"]["pids_events"].get("max", 0), 1)
        self.assertTrue(result["cleanup"]["cgroup_removed"])
        self.assertEqual(process_has_marker(marker), [])

    def test_15_file_size_limit_blocks_large_writes(self) -> None:
        result = run_payload(
            """
            try:
                with open('/tmp/big', 'wb') as handle:
                    handle.write(b'x' * (32 * 1024 * 1024))
                print('BIG_WRITE_OK')
            except OSError as exc:
                print('BIG_BLOCKED', exc.errno, exc)
            with open('/tmp/small', 'wb') as handle:
                handle.write(b'x' * 4096)
            print('SMALL_OK')
            """,
            rlimit_fsize_mb=1,
        )
        self.assertIn("SMALL_OK", result["stdout"])
        self.assertNotIn("BIG_WRITE_OK", result["stdout"])
        self.assertTrue(
            "BIG_BLOCKED" in result["stdout"]
            or result["signal"] == 25
            or result["exit_code"] == 128 + 25
        )
        self.assertTrue(result["cleanup"]["cgroup_removed"])

    def test_16_script_mode_mounts_only_the_script(self) -> None:
        script_dir = Path(tempfile.mkdtemp(prefix="snugpy-script-"))
        script = script_dir / "task.py"
        script.write_text(
            "import os, sys\n"
            "print('ARGV', sys.argv)\n"
            f"print('HOST_SCRIPT_DIR_VISIBLE', os.path.exists({str(script_dir)!r}))\n"
            "print('SCRIPT_CONTENT_VISIBLE', os.path.exists('/sandbox/task.py'))\n"
        )
        try:
            result = run_payload(
                "",
                script=script,
            )
            self.assertTrue(result["ok"], result["stderr"])
            self.assertIn("ARGV ['/sandbox/task.py']", result["stdout"])
            self.assertIn("HOST_SCRIPT_DIR_VISIBLE False", result["stdout"])
            self.assertIn("SCRIPT_CONTENT_VISIBLE True", result["stdout"])
        finally:
            script.unlink(missing_ok=True)
            script_dir.rmdir()

    def test_19_missing_libseccomp_fails_closed(self) -> None:
        import snugpy_sandbox

        with mock.patch.object(snugpy_sandbox, "LIBSECCOMP", None):
            result = run_payload("print('PAYLOAD_RAN')", seccomp=True)
        self.assertFalse(result["ok"])
        self.assertIn("seccomp requested but unavailable", result["error"])
        self.assertIn("libseccomp not found", result["seccomp"]["reason"])
        self.assertIsNone(result["exit_code"])
        self.assertEqual(result["stdout"], "")
        self.assertTrue(result["cleanup"]["cgroup_removed"])


    def test_20_missing_cgroup_delegation_fails_closed(self) -> None:
        import snugpy_sandbox

        unavailable = (
            None,
            {"enabled": False, "reason": "test: delegation unavailable"},
        )
        with mock.patch.object(
            snugpy_sandbox, "find_cgroup_base", return_value=unavailable
        ):
            result = run_payload("print('PAYLOAD_RAN')", cgroup=True)
            fallback = run_payload(
                """
                import resource
                print('AS', resource.getrlimit(resource.RLIMIT_AS))
                """,
                cgroup=False,
                rlimit_as_mb=384,
            )
        self.assertFalse(result["ok"])
        self.assertIn("cgroup requested but unavailable", result["error"])
        self.assertIn("delegation unavailable", result["cgroup"]["reason"])
        self.assertEqual(result["stdout"], "")
        # The explicit rlimits-only opt-out still runs.
        self.assertTrue(fallback["ok"], fallback["stderr"])
        self.assertFalse(fallback["cgroup"]["enabled"])
        self.assertIn(str(384 * MIB), fallback["stdout"])

    @requires_cgroup
    def test_18_cpu_bandwidth_limit_is_enforced(self) -> None:
        result = run_payload(
            """
            import time
            deadline = time.monotonic() + 0.8
            while time.monotonic() < deadline:
                pass
            print('BURNED')
            """,
            cpu_max="10000 100000",
            wall_timeout_s=5,
        )
        self.assertTrue(result["ok"], result["stderr"])
        self.assertIn("BURNED", result["stdout"])
        cgroup = result["cgroup"]
        if "cpu" not in cgroup["controllers"]:
            self.skipTest("cpu controller is not delegated")
        stats = cgroup.get("cpu_stat", {})
        self.assertGreater(stats.get("nr_throttled", 0), 0)
        self.assertLess(stats.get("usage_usec", 10**9), 400_000)
        self.assertTrue(result["cleanup"]["cgroup_removed"])

    def test_17_no_seccomp_and_no_cgroup_fallbacks_are_explicit(self) -> None:
        result = run_payload(
            """
            import ctypes
            libc = ctypes.CDLL(None, use_errno=True)
            status = [l.strip() for l in open('/proc/self/status')
                      if l.startswith(('Seccomp:', 'NoNewPrivs:'))]
            ctypes.set_errno(0)
            ptrace_rc = libc.ptrace(0, 0, None, None)
            ptrace_errno = ctypes.get_errno()
            ctypes.set_errno(0)
            unshare_rc = libc.unshare(0x10000000)
            unshare_errno = ctypes.get_errno()
            print('STATUS', status)
            print('PTRACE', ptrace_rc, ptrace_errno)
            print('UNSHARE_USER', unshare_rc, unshare_errno)
            """,
            seccomp=False,
            cgroup=False,
        )
        self.assertTrue(result["ok"], result["stderr"])
        self.assertFalse(result["seccomp"]["enabled"])
        self.assertFalse(result["cgroup"]["enabled"])
        self.assertIn("Seccomp:\\t0", result["stdout"])
        self.assertIn("NoNewPrivs:\\t1", result["stdout"])
        self.assertIn("PTRACE 0 0", result["stdout"])
        # bwrap --disable-userns still applies without our seccomp profile.
        self.assertIn("UNSHARE_USER -1", result["stdout"])
        self.assertNotIn("UNSHARE_USER 0", result["stdout"])
        self.assertTrue(result["cleanup"]["cgroup_removed"])

    @requires_seccomp
    @requires_x86_64
    def test_21_clone_namespace_flags_denied_threads_allowed(self) -> None:
        result = run_payload(
            """
            import ctypes, os, threading
            libc = ctypes.CDLL(None, use_errno=True)
            libc.syscall.restype = ctypes.c_long
            for name, flag in (('NEWUSER', 0x10000000), ('NEWNS', 0x20000),
                               ('NEWNET', 0x40000000), ('NEWPID', 0x20000000)):
                ctypes.set_errno(0)
                rc = libc.syscall(56, flag | 17, 0, 0, 0, 0)  # raw clone()
                if rc == 0:
                    os._exit(0)
                print('CLONE', name, rc, ctypes.get_errno())
            ctypes.set_errno(0)
            print('CLONE3', libc.syscall(435, 0, 0), ctypes.get_errno())
            box = []
            thread = threading.Thread(target=lambda: box.append(1))
            thread.start()
            thread.join()
            print('THREAD', box)
            pid = os.fork()
            if pid == 0:
                os._exit(7)
            print('FORK', os.waitpid(pid, 0)[1] >> 8)
            """
        )
        self.assertTrue(result["ok"], result["stderr"])
        for name in ("NEWUSER", "NEWNS", "NEWNET", "NEWPID"):
            self.assertIn(f"CLONE {name} -1 1", result["stdout"])
        self.assertIn("CLONE3 -1 38", result["stdout"])
        self.assertIn("THREAD [1]", result["stdout"])
        self.assertIn("FORK 7", result["stdout"])

    @requires_seccomp
    @requires_x86_64
    def test_22_non_native_syscall_abis_are_killed(self) -> None:
        # x32 ptrace (521 | __X32_SYSCALL_BIT) and i386 ptrace via int 0x80.
        # Without the bad-arch action both bypass the x86_64 rule list.
        x32 = run_payload(
            """
            import ctypes
            libc = ctypes.CDLL(None, use_errno=True)
            libc.syscall.restype = ctypes.c_long
            print('X32', libc.syscall(0x40000000 | 521, 0, 0, 0, 0), flush=True)
            """
        )
        i386 = run_payload(
            """
            import ctypes, mmap
            code = bytes.fromhex('b81a00000031db31c931d2cd80c3')
            buf = mmap.mmap(-1, 4096, prot=mmap.PROT_READ | mmap.PROT_WRITE
                            | mmap.PROT_EXEC)
            buf.write(code)
            addr = ctypes.addressof(ctypes.c_char.from_buffer(buf))
            print('I386', ctypes.CFUNCTYPE(ctypes.c_int)(addr)(), flush=True)
            """
        )
        for result, label in ((x32, "X32"), (i386, "I386")):
            self.assertFalse(result["ok"])
            self.assertEqual(result["signal"], 31, result)  # SIGSYS
            self.assertNotIn(label, result["stdout"])

    def test_23_output_is_capped(self) -> None:
        result = run_payload(
            "import sys; sys.stdout.write('x' * 3_000_000)",
            max_output_bytes=64 * 1024,
        )
        self.assertTrue(result["ok"], result["stderr"])
        self.assertEqual(len(result["stdout"]), 64 * 1024)
        self.assertTrue(result["stdout_truncated"])
        self.assertFalse(result["stderr_truncated"])

    def test_24_status_and_seccomp_fds_are_not_visible(self) -> None:
        result = run_payload(
            "import os; print('FDS', sorted(int(fd) for fd in os.listdir('/proc/self/fd')))"
        )
        self.assertTrue(result["ok"], result["stderr"])
        # 0-2 plus the fd opened by listdir itself.
        fds = json.loads(result["stdout"].split("FDS ", 1)[1])
        self.assertLessEqual(len(fds), 4)

    def test_25_timeout_without_cgroup_kills_children(self) -> None:
        marker = f"snugpy-nocg-child-{os.getpid()}"
        child_code = f"import time; print('{marker}', flush=True); time.sleep(30)"
        result = run_payload(
            f"""
            import subprocess, time
            subprocess.Popen(['/usr/bin/python3', '-s', '-c', {child_code!r}])
            print('PARENT_READY', flush=True)
            time.sleep(30)
            """,
            cgroup=False,
            wall_timeout_s=0.8,
        )
        self.assertTrue(result["timed_out"])
        self.assertLess(result["duration_ms"], 5000)
        self.assertEqual(process_has_marker(marker), [])

    @requires_cgroup
    def test_26_cgroup_and_payload_cleaned_up_on_launcher_exception(self) -> None:
        import snugpy_sandbox

        base = Path(FEATURES["cgroup_v2"]["base"])
        prefix = f"snugpy-sandbox-{os.getpid()}-"
        marker = f"snugpy-exc-{os.getpid()}"

        class ExplodingThread(threading.Thread):
            def start(self) -> None:
                raise RuntimeError("injected launcher failure")

        with mock.patch.object(snugpy_sandbox.threading, "Thread", ExplodingThread):
            with self.assertRaises(RuntimeError):
                run_payload(f"import time; print('{marker}'); time.sleep(30)")
        self.assertEqual([p for p in base.iterdir() if p.name.startswith(prefix)], [])
        self.assertEqual(process_has_marker(marker), [])

    @requires_cgroup
    def test_27_cgroup_removed_when_bwrap_fails_to_start(self) -> None:
        import snugpy_sandbox

        base = Path(FEATURES["cgroup_v2"]["base"])
        prefix = f"snugpy-sandbox-{os.getpid()}-"
        with mock.patch.object(
            snugpy_sandbox.subprocess, "Popen", side_effect=OSError("injected")
        ):
            result = run_payload("print(1)")
        self.assertIn("failed to start bwrap", result["error"])
        self.assertTrue(result["cleanup"]["cgroup_removed"])
        self.assertEqual([p for p in base.iterdir() if p.name.startswith(prefix)], [])

    def test_28_bwrap_setup_failure_is_an_error(self) -> None:
        # bwrap exits 1 before the payload; that must not look like exit 1.
        missing = Path(tempfile.gettempdir()) / f"snugpy-missing-{os.getpid()}"
        import snugpy_sandbox

        real_exists = Path.exists
        with mock.patch.object(
            snugpy_sandbox.Path,
            "exists",
            lambda self: True if self == missing else real_exists(self),
        ):
            result = run_payload("print(1)", extra_ro_binds=(missing,))
        self.assertFalse(result["ok"])
        self.assertIn("without starting the payload", result["error"])


if __name__ == "__main__":

    unittest.main(verbosity=2)
