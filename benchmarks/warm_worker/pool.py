"""Minimal warm CPython worker pool for short agent code tasks.

Experimental prototype.

The pool keeps a fixed number of persistent CPython subprocesses. Each task is
a JSON request over the worker's stdin; the response carries captured stdout,
stderr, and any exception. Workers are reused, so warm task latency excludes
interpreter startup.

This is NOT a security sandbox. Workers are ordinary subprocesses with the
caller's OS authority. ``reset`` clears Python globals between tasks; it is a
cleanliness feature, not isolation. Run untrusted code only behind an external
boundary (container, VM, or a configured namespace/seccomp policy).

Timeout and cancellation are hard stops: the pool kills the worker's process
group and starts a replacement. A killed worker loses all session state.
Captured stdout and stderr are capped per stream; see ``max_output_chars``.
"""

from __future__ import annotations

import json
import os
import queue
import select
import signal
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path

DEFAULT_WORKER_PATH = Path(__file__).with_name("worker.py")
DEFAULT_MAX_OUTPUT_CHARS = 1_000_000
# Worker-side cap for error, message, and traceback text, in characters.
_DETAIL_CHARS = 8100
# Worst-case JSON size of one character (a non-BMP code point as two \\u
# escapes), plus room for the fixed fields.
_JSON_BYTES_PER_CHAR = 12
_MESSAGE_OVERHEAD = 65536


class PoolClosedError(RuntimeError):
    """Raised when a closed pool is used."""


class WorkerStartError(RuntimeError):
    """Raised when a worker process cannot be started or does not greet."""


class _WorkerTimeout(Exception):
    """Internal: no response before the deadline."""


class _WorkerDied(Exception):
    """Internal: the worker closed its protocol stream."""


@dataclass(slots=True)
class TaskResult:
    """Result of one task executed by a warm worker.

    Attributes:
        ok: True when the code ran without raising.
        stdout: Captured ``sys.stdout`` text, at most ``max_output_chars``.
        stderr: Captured ``sys.stderr`` text, at most ``max_output_chars``.
        error: Exception class name, ``"Timeout"``, ``"Cancelled"``, or
            ``"WorkerDied"``; None when ``ok`` is true.
        message: Short error message, when available.
        traceback: Formatted traceback for a user-code exception.
        worker_pid: OS process that executed the task.
        elapsed_ms: Worker round-trip time measured by the pool.
        timed_out: True when the deadline killed the worker.
        cancelled: True when ``WorkerSession.cancel()`` killed the worker.
        stdout_truncated: True when stdout exceeded the cap and was cut.
        stderr_truncated: True when stderr exceeded the cap and was cut.
    """

    ok: bool
    stdout: str = ""
    stderr: str = ""
    error: str | None = None
    message: str | None = None
    traceback: str | None = None
    worker_pid: int | None = None
    elapsed_ms: float = 0.0
    timed_out: bool = False
    cancelled: bool = False
    stdout_truncated: bool = False
    stderr_truncated: bool = False

    def to_dict(self) -> dict:
        """Return a JSON-serializable dictionary."""
        return asdict(self)


def _deadline(timeout: float | None) -> float | None:
    return None if timeout is None else time.monotonic() + timeout


def _elapsed_ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 4)


class _Worker:
    """One persistent worker subprocess."""

    def __init__(
        self,
        python: str,
        worker_path: Path,
        start_timeout: float,
        max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS,
    ) -> None:
        self.python = python
        self.worker_path = worker_path
        self.start_timeout = start_timeout
        self.max_output_chars = max_output_chars
        # A reply holds two capped streams plus error, message, and traceback.
        self.max_message_bytes = (
            _JSON_BYTES_PER_CHAR * (2 * max_output_chars + 3 * _DETAIL_CHARS)
            + _MESSAGE_OVERHEAD
        )
        self.proc: subprocess.Popen[bytes] | None = None
        self.pid: int | None = None
        self._buffer = bytearray()
        self._next_id = 0
        self._stderr_file = None
        self._closed = False

    def start(self) -> None:
        """Spawn the worker and wait for its ready message."""
        # Kept open for the worker's lifetime; closed in close().
        stderr_file = tempfile.TemporaryFile(  # noqa: SIM115
            prefix="snugpy-warm-worker-"
        )
        try:
            # A new session makes the worker a process group leader, so kill()
            # also stops processes that task code spawned.
            self.proc = subprocess.Popen(
                [
                    self.python,
                    "-s",
                    str(self.worker_path),
                    "--max-output-chars",
                    str(self.max_output_chars),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=stderr_file,
                bufsize=0,
                start_new_session=True,
            )
        except OSError as exc:
            stderr_file.close()
            raise WorkerStartError(f"cannot start {self.python!r}: {exc}") from exc
        self._stderr_file = stderr_file
        try:
            greeting = self._read_message(time.monotonic() + self.start_timeout)
        except (_WorkerTimeout, _WorkerDied) as exc:
            self.kill()
            self.close()
            raise WorkerStartError(f"worker did not become ready: {exc}") from exc
        if greeting.get("event") != "ready":
            self.kill()
            self.close()
            raise WorkerStartError(f"unexpected worker greeting: {greeting!r}")
        self.pid = int(greeting["pid"])

    @property
    def alive(self) -> bool:
        return self.proc is not None and not self._closed and self.proc.poll() is None

    def _stderr_tail(self, limit: int = 2000) -> str:
        if self._stderr_file is None:
            return ""
        try:
            self._stderr_file.seek(0, os.SEEK_END)
            size = self._stderr_file.tell()
            self._stderr_file.seek(max(0, size - limit))
            return self._stderr_file.read(limit).decode("utf-8", "replace")
        except (OSError, ValueError):
            return ""

    def _read_message(self, deadline: float | None) -> dict:
        scanned = 0
        while (end := self._buffer.find(b"\n", scanned)) < 0:
            scanned = len(self._buffer)
            if scanned > self.max_message_bytes:
                raise _WorkerDied(
                    f"worker message exceeds {self.max_message_bytes} bytes"
                )
            if self.proc is None or self.proc.stdout is None:
                raise _WorkerDied("worker is closed")
            remaining = None if deadline is None else deadline - time.monotonic()
            if remaining is not None and remaining <= 0:
                raise _WorkerTimeout()
            try:
                readable, _, _ = select.select([self.proc.stdout], [], [], remaining)
            except (OSError, ValueError) as exc:
                raise _WorkerDied(f"select failed: {exc}") from exc
            if not readable:
                raise _WorkerTimeout()
            chunk = os.read(self.proc.stdout.fileno(), 65536)
            if not chunk:
                raise _WorkerDied(self._stderr_tail() or "worker closed stdout")
            self._buffer += chunk
        if end > self.max_message_bytes:
            raise _WorkerDied(f"worker message exceeds {self.max_message_bytes} bytes")
        line = bytes(self._buffer[:end])
        del self._buffer[: end + 1]
        try:
            message = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise _WorkerDied(f"invalid worker message {line[:200]!r}: {exc}") from exc
        if not isinstance(message, dict):
            raise _WorkerDied(f"invalid worker message {line[:200]!r}")
        return message

    def request(self, payload: dict, deadline: float | None) -> dict:
        """Send one request and wait for its response."""
        if self.proc is None or self.proc.stdin is None or self.proc.poll() is not None:
            raise _WorkerDied(self._stderr_tail() or "worker is not running")
        self._next_id += 1
        message = {"id": self._next_id, **payload}
        data = memoryview(
            json.dumps(message, separators=(",", ":")).encode("utf-8") + b"\n"
        )
        try:
            # stdin is unbuffered; a raw write can be partial.
            while data:
                data = data[self.proc.stdin.write(data) :]
        except (BrokenPipeError, OSError, ValueError) as exc:
            raise _WorkerDied(self._stderr_tail() or str(exc)) from exc
        try:
            reply = self._read_message(deadline)
        except BaseException:
            # A reply may still be in flight; the stream cannot be reused.
            self.kill()
            raise
        if reply.get("id") != message["id"]:
            self.kill()
            raise _WorkerDied(f"reply id mismatch: {reply!r}")
        return reply

    def _kill_group(self) -> None:
        if self.proc is None:
            return
        try:
            os.killpg(self.proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass

    def kill(self) -> None:
        """Hard-stop the worker and its process group. Safe to repeat."""
        proc = self.proc
        if proc is None:
            return
        # Kill the group before reaping, while the leader pid is still held.
        self._kill_group()
        try:
            proc.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            pass

    def close(self) -> None:
        """Ask the worker to exit, then release pipes and the stderr file."""
        if self._closed:
            return
        self._closed = True
        proc = self.proc
        if proc is not None:
            if proc.poll() is None:
                try:
                    self._next_id += 1
                    if proc.stdin is not None:
                        proc.stdin.write(
                            b'{"id": %d, "op": "shutdown"}\n' % self._next_id
                        )
                        proc.stdin.flush()
                except (BrokenPipeError, OSError, ValueError):
                    pass
                try:
                    proc.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            # Also stops background processes that task code left behind.
            self.kill()
            for stream in (proc.stdin, proc.stdout):
                try:
                    if stream is not None:
                        stream.close()
                except OSError:
                    pass
        if self._stderr_file is not None:
            try:
                self._stderr_file.close()
            except OSError:
                pass


class WorkerSession:
    """Exclusive checkout of one warm worker.

    A session keeps Python state across ``run`` calls. It is not thread-safe;
    ``cancel()`` is the only method intended for another thread while ``run``
    is blocked.
    """

    def __init__(self, pool: WarmWorkerPool, worker: _Worker) -> None:
        self._pool = pool
        self._worker = worker
        self._cancelled = False
        self._released = False
        self._lock = threading.Lock()

    @property
    def pid(self) -> int | None:
        """OS process id of the checked-out worker."""
        return self._worker.pid

    def run(self, code: str, timeout: float | None = None) -> TaskResult:
        """Execute code on this worker.

        Args:
            code: Python source to execute.
            timeout: Maximum seconds to wait for the result. On expiry the
                worker is killed and the result has ``timed_out=True``.

        Returns:
            The task result. User-code exceptions and timeouts are reported in
            the result, not raised.

        Raises:
            RuntimeError: If the session was already released.
            PoolClosedError: If the worker must be replaced after a timeout
                or cancel and the pool is closed.
        """
        if self._released:
            raise RuntimeError("session has already been released")
        return self._run_deadline(code, _deadline(timeout))

    def _run_deadline(self, code: str, deadline: float | None) -> TaskResult:
        with self._lock:
            # A timeout or cancel killed the previous worker; start fresh.
            if not self._worker.alive:
                self._worker = self._pool._replace(self._worker)
            self._cancelled = False
        start = time.perf_counter()
        try:
            reply = self._worker.request({"op": "exec", "code": code}, deadline)
        except _WorkerTimeout:
            self._worker.kill()
            return TaskResult(
                ok=False,
                error="Timeout",
                message="task exceeded its deadline",
                worker_pid=self._worker.pid,
                elapsed_ms=_elapsed_ms(start),
                timed_out=True,
            )
        except _WorkerDied as exc:
            self._worker.kill()
            if self._cancelled:
                return TaskResult(
                    ok=False,
                    error="Cancelled",
                    message="task cancelled by caller",
                    worker_pid=self._worker.pid,
                    elapsed_ms=_elapsed_ms(start),
                    cancelled=True,
                )
            return TaskResult(
                ok=False,
                error="WorkerDied",
                message=str(exc),
                worker_pid=self._worker.pid,
                elapsed_ms=_elapsed_ms(start),
            )

        elapsed_ms = _elapsed_ms(start)
        if reply.get("event") != "done":
            self._worker.kill()
            return TaskResult(
                ok=False,
                error="WorkerDied",
                message=f"unexpected worker message: {reply!r}",
                worker_pid=self._worker.pid,
                elapsed_ms=elapsed_ms,
            )
        return TaskResult(
            ok=bool(reply.get("ok")),
            stdout=reply.get("stdout", ""),
            stderr=reply.get("stderr", ""),
            error=reply.get("error"),
            message=reply.get("message"),
            traceback=reply.get("traceback"),
            worker_pid=self._worker.pid,
            elapsed_ms=elapsed_ms,
            stdout_truncated=bool(reply.get("stdout_truncated")),
            stderr_truncated=bool(reply.get("stderr_truncated")),
        )

    def cancel(self) -> None:
        """Cancel the in-flight task by killing the worker.

        The blocked ``run`` returns a result with ``cancelled=True``. The
        next ``run`` on this session starts a replacement worker; session
        state is lost. If the task already finished, its result stands.
        Calls after ``release()`` are ignored.
        """
        with self._lock:
            if self._released:
                return
            self._cancelled = True
            self._worker.kill()

    def release(self) -> None:
        """Return the worker to the pool, resetting its Python state."""
        with self._lock:
            if self._released:
                return
            self._released = True
        self._pool._release(self._worker)

    def __enter__(self) -> WorkerSession:  # noqa: PYI034 - Python 3.10 support
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.release()


class WarmWorkerPool:
    """Fixed-size pool of persistent CPython workers.

    Args:
        python: Interpreter used for workers. Defaults to ``sys.executable``.
        size: Number of workers. Each worker is one OS process.
        start_timeout: Seconds to wait for a worker's ready message.
        worker_path: Path to ``worker.py``. Defaults to the copy next to this
            module.
        max_output_chars: Per-task cap on captured stdout and on captured
            stderr, in characters. Extra output is dropped and the result's
            ``stdout_truncated``/``stderr_truncated`` flag is set.

    The pool is thread-safe. ``run`` uses any idle worker and resets Python
    globals before reuse. Use ``checkout`` when a sequence of tasks must share
    state on one worker.
    """

    def __init__(
        self,
        python: str | os.PathLike[str] | None = None,
        *,
        size: int = 1,
        start_timeout: float = 10.0,
        worker_path: str | os.PathLike[str] | None = None,
        max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS,
    ) -> None:
        if size < 1:
            raise ValueError("size must be at least 1")
        if max_output_chars < 0:
            raise ValueError("max_output_chars must not be negative")
        self.max_output_chars = max_output_chars
        self.python = os.fspath(python) if python is not None else sys.executable
        self.size = size
        self.start_timeout = start_timeout
        self.worker_path = (
            Path(worker_path) if worker_path is not None else DEFAULT_WORKER_PATH
        )
        self._idle: queue.LifoQueue[_Worker] = queue.LifoQueue()
        self._all: set[_Worker] = set()
        self._lock = threading.RLock()
        self._closed = False
        self._started = False

    def start(self) -> WarmWorkerPool:
        """Start all workers and wait until each is ready."""
        with self._lock:
            if self._closed:
                raise PoolClosedError("pool is closed")
            if self._started:
                return self
            self._started = True
            try:
                for _ in range(self.size):
                    self._idle.put(self._spawn_locked())
            except BaseException:
                self._closed = True
                workers = list(self._all)
                self._all.clear()
                for worker in workers:
                    worker.close()
                raise
        return self

    def _spawn_locked(self) -> _Worker:
        worker = _Worker(
            self.python, self.worker_path, self.start_timeout, self.max_output_chars
        )
        worker.start()
        self._all.add(worker)
        return worker

    def _acquire(self, deadline: float | None) -> _Worker:
        while True:
            if self._closed:
                raise PoolClosedError("pool is closed")
            try:
                worker = self._idle.get_nowait()
            except queue.Empty:
                worker = None
            if worker is not None:
                if worker.alive:
                    return worker
                self._discard(worker)
                continue
            with self._lock:
                if self._closed:
                    raise PoolClosedError("pool is closed")
                if len(self._all) < self.size:
                    return self._spawn_locked()
            remaining = None if deadline is None else deadline - time.monotonic()
            if remaining is not None and remaining <= 0:
                raise TimeoutError("timed out waiting for an idle worker")
            try:
                worker = self._idle.get(
                    timeout=0.1 if remaining is None else min(0.1, remaining)
                )
            except queue.Empty:
                continue
            if worker.alive:
                return worker
            self._discard(worker)

    def _release(self, worker: _Worker) -> None:
        if not worker.alive:
            self._discard(worker)
            return
        try:
            reply = worker.request(
                {"op": "reset"}, time.monotonic() + self.start_timeout
            )
            if not reply.get("ok"):
                raise _WorkerDied(f"reset failed: {reply!r}")
        except (_WorkerTimeout, _WorkerDied):
            self._discard(worker)
            return
        with self._lock:
            if self._closed:
                discard = True
            else:
                self._idle.put(worker)
                discard = False
        if discard:
            self._discard(worker)

    def _discard(self, worker: _Worker) -> None:
        with self._lock:
            if worker in self._all:
                self._all.remove(worker)
                if not self._closed and self._started:
                    try:
                        self._idle.put(self._spawn_locked())
                    except WorkerStartError:
                        pass
        # Close even when close() already dropped the worker from _all, so
        # pipes and the stderr file of checked-out workers are released.
        worker.close()

    def _replace(self, worker: _Worker) -> _Worker:
        """Swap a dead checked-out worker for a new one owned by the caller."""
        with self._lock:
            self._all.discard(worker)
            if self._closed:
                worker.close()
                raise PoolClosedError("pool is closed")
            try:
                replacement = self._spawn_locked()
            finally:
                worker.close()
        return replacement

    def _checkout_deadline(self, deadline: float | None) -> WorkerSession:
        self.start()
        return WorkerSession(self, self._acquire(deadline))

    def checkout(self, timeout: float | None = None) -> WorkerSession:
        """Check out one worker, waiting up to ``timeout`` seconds.

        Args:
            timeout: Maximum seconds to wait for an idle worker.

        Returns:
            A session. Use it as a context manager or call ``release()``.

        Raises:
            TimeoutError: If no worker becomes idle before the deadline.
            PoolClosedError: If the pool is closed.
        """
        return self._checkout_deadline(_deadline(timeout))

    def run(self, code: str, timeout: float | None = None) -> TaskResult:
        """Run one short task on any idle worker.

        The worker's Python globals are reset before it is reused, so separate
        ``run`` calls do not share state. Use ``checkout`` for stateful turns.

        Args:
            code: Python source to execute.
            timeout: Maximum seconds for queue wait plus execution.

        Returns:
            The task result.

        Raises:
            TimeoutError: If no worker becomes idle before the deadline.
            PoolClosedError: If the pool is closed.
        """
        deadline = _deadline(timeout)
        session = self._checkout_deadline(deadline)
        try:
            return session._run_deadline(code, deadline)
        finally:
            session.release()

    @property
    def worker_pids(self) -> list[int]:
        """PIDs of live workers currently owned by the pool."""
        with self._lock:
            return [worker.pid for worker in self._all if worker.pid is not None]

    def close(self) -> None:
        """Stop all workers. Safe to call more than once."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            workers = list(self._all)
            self._all.clear()
            idle = set()
            while True:
                try:
                    idle.add(self._idle.get_nowait())
                except queue.Empty:
                    break
        for worker in workers:
            if worker in idle:
                worker.close()
            else:
                # Checked out: another thread may be blocked on its pipes.
                # Kill it; the session's release() closes the pipes.
                worker.kill()

    def __enter__(self) -> WarmWorkerPool:  # noqa: PYI034 - Python 3.10 support
        return self.start()

    def __exit__(self, *exc_info: object) -> None:
        self.close()
