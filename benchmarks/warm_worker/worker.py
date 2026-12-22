#!/usr/bin/env python3
"""Persistent CPython worker for the warm worker pool prototype.

Experimental prototype. The worker speaks line-delimited JSON over
stdin/stdout and executes many requests in one process. State persists in a
module-level namespace until the parent sends ``reset``.

This is NOT a security boundary. The worker is a normal CPython subprocess
with the OS authority of the user that started it: filesystem, network, env,
subprocess creation, and ctypes are all available to task code.

Parent -> worker:
  {"id": 1, "op": "exec", "code": "..."}
  {"id": 2, "op": "reset"}
  {"id": 3, "op": "shutdown"}

Worker -> parent:
  {"event": "ready", "pid": 1234}
  {"event": "done", "id": 1, "ok": true, "stdout": "...", "stderr": "",
   "stdout_truncated": false, "stderr_truncated": false}
  {"event": "done", "id": 1, "ok": false, "stdout": "", "stderr": "...",
   "stdout_truncated": false, "stderr_truncated": false,
   "error": "ZeroDivisionError", "message": "...", "traceback": "..."}

Capture is at the ``sys.stdout``/``sys.stderr`` level and keeps at most
``--max-output-chars`` characters per stream; the rest is dropped and the
``*_truncated`` flag is set. ``error``, ``message``, and ``traceback`` are
cut to ``DETAIL_LIMIT`` characters. Direct file-descriptor writes (``os.write``, C
extensions) bypass capture. The protocol uses private duplicates of fds 0 and
1, and fds 0, 1, and 2 point at the null device, so task code and its child
processes cannot read requests or corrupt response framing through them.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
import traceback
from typing import TextIO

DEFAULT_MAX_OUTPUT_CHARS = 1_000_000
DETAIL_LIMIT = 8000

_protocol_stream: TextIO | None = None


class CappedText(io.TextIOBase):
    """Text sink that keeps the first ``limit`` characters written to it."""

    def __init__(self, limit: int) -> None:
        super().__init__()
        self.limit = limit
        self.size = 0
        self.truncated = False
        self._parts: list[str] = []

    def writable(self) -> bool:
        return True

    def write(self, text: str) -> int:
        if not isinstance(text, str):
            raise TypeError(f"write() argument must be str, not {type(text).__name__}")
        room = self.limit - self.size
        if len(text) > room:
            self.truncated = True
            kept = text[: max(room, 0)]
        else:
            kept = text
        if kept:
            self._parts.append(kept)
            self.size += len(kept)
        return len(text)

    def getvalue(self) -> str:
        return "".join(self._parts)


def _isolate_protocol_streams() -> tuple[TextIO, TextIO]:
    """Keep private protocol descriptors and detach task I/O from them.

    fds 0 and 1 are duplicated for the protocol (``os.dup`` descriptors are
    not inherited by child processes), then fds 0, 1, and 2 are pointed at the
    null device. Direct reads get EOF and direct writes are discarded instead
    of consuming requests or corrupting the JSON channel. Python-level
    ``print`` is captured by ``redirect_stdout``.
    """
    requests = os.fdopen(os.dup(0), "r", encoding="utf-8")
    protocol = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    devnull = os.open(os.devnull, os.O_RDWR)
    try:
        for fd in (0, 1, 2):
            os.dup2(devnull, fd)
    finally:
        os.close(devnull)
    return requests, protocol


def send(message: dict) -> None:
    """Write one protocol message to the parent."""
    if _protocol_stream is None:
        raise RuntimeError("protocol stream is not initialized")
    _protocol_stream.write(json.dumps(message, separators=(",", ":")) + "\n")
    _protocol_stream.flush()


@contextlib.contextmanager
def redirect_stdin(stream: TextIO):
    """Replace ``sys.stdin`` for the duration of a task.

    ``contextlib`` provides ``redirect_stdout`` and ``redirect_stderr`` but no
    stdin equivalent. Task code must not read the protocol pipe.
    """
    previous = sys.stdin
    sys.stdin = stream
    try:
        yield
    finally:
        sys.stdin = previous


def fresh_namespace() -> dict:
    return {"__name__": "__main__"}


def _clip(text: str) -> str:
    if len(text) <= DETAIL_LIMIT:
        return text
    return text[:DETAIL_LIMIT] + "... [truncated]"


def _describe(exc: BaseException) -> tuple[str, str]:
    """Message and traceback for exc; a raising ``__str__`` must not kill us."""
    try:
        message = str(exc)
    except BaseException:  # noqa: BLE001 - task-defined __str__
        message = "<exception str() failed>"
    try:
        trace = traceback.format_exc(limit=5)
    except BaseException:  # noqa: BLE001 - task-defined __str__
        trace = f"{type(exc).__name__}: {message}"
    return _clip(message), _clip(trace)


def main() -> None:
    global _protocol_stream
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--max-output-chars", type=int, default=DEFAULT_MAX_OUTPUT_CHARS
    )
    args = parser.parse_args()
    requests, _protocol_stream = _isolate_protocol_streams()
    namespace = fresh_namespace()
    send({"event": "ready", "pid": os.getpid()})

    for line in requests:
        request = json.loads(line)
        op = request.get("op")
        if op == "shutdown":
            return
        if op == "reset":
            namespace = fresh_namespace()
            send({"event": "done", "id": request.get("id"), "ok": True})
            continue
        if op != "exec":
            send(
                {
                    "event": "done",
                    "id": request.get("id"),
                    "ok": False,
                    "error": "ProtocolError",
                    "message": f"unknown op: {op!r}",
                }
            )
            continue

        stdout = CappedText(args.max_output_chars)
        stderr = CappedText(args.max_output_chars)
        try:
            with (
                contextlib.redirect_stdout(stdout),
                contextlib.redirect_stderr(stderr),
                redirect_stdin(io.StringIO()),
            ):
                # Task code is the payload; this is not a security boundary.
                exec(  # noqa: S102
                    compile(request["code"], "<warm-worker>", "exec"), namespace
                )
        except BaseException as exc:  # noqa: BLE001 - the parent classifies
            message, trace = _describe(exc)
            send(
                {
                    "event": "done",
                    "id": request.get("id"),
                    "ok": False,
                    "stdout": stdout.getvalue(),
                    "stderr": stderr.getvalue(),
                    "stdout_truncated": stdout.truncated,
                    "stderr_truncated": stderr.truncated,
                    "error": _clip(type(exc).__name__),
                    "message": message,
                    "traceback": trace,
                }
            )
        else:
            send(
                {
                    "event": "done",
                    "id": request.get("id"),
                    "ok": True,
                    "stdout": stdout.getvalue(),
                    "stderr": stderr.getvalue(),
                    "stdout_truncated": stdout.truncated,
                    "stderr_truncated": stderr.truncated,
                }
            )


if __name__ == "__main__":
    main()
