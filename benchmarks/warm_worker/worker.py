#!/usr/bin/env python3
"""Persistent CPython worker for the warm worker pool prototype.

The worker speaks line-delimited JSON over stdin/stdout and executes many
requests in one process. State persists in a module-level namespace until the
parent sends ``reset``.

This is NOT a security boundary. The worker is a normal CPython subprocess
with the OS authority of the user that started it: filesystem, network, env,
subprocess creation, and ctypes are all available to task code.

Parent -> worker:
  {"id": 1, "op": "exec", "code": "..."}
  {"id": 2, "op": "reset"}
  {"id": 3, "op": "shutdown"}

Worker -> parent:
  {"event": "ready", "pid": 1234}
  {"event": "done", "id": 1, "ok": true, "stdout": "...", "stderr": ""}
  {"event": "done", "id": 1, "ok": false, "stdout": "", "stderr": "...",
   "error": "ZeroDivisionError", "message": "...", "traceback": "..."}

Capture is at the ``sys.stdout``/``sys.stderr`` level. Direct file-descriptor
writes (``os.write``, C extensions) bypass capture; the protocol stream is a
duplicated descriptor so such writes cannot corrupt request/response framing.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import traceback
from typing import TextIO

_protocol_stream: TextIO | None = None


def _isolate_protocol_stream() -> TextIO:
    """Keep a private protocol descriptor and detach task output from it.

    fd 1 is duplicated for the protocol, then fd 1 and fd 2 are pointed at
    the null device. ``sys.stdout``/``sys.stderr`` still refer to fds 1 and 2,
    so direct writes from task code are discarded instead of corrupting the
    JSON channel. Python-level ``print`` is captured by ``redirect_stdout``.
    """
    protocol = os.fdopen(
        os.dup(sys.stdout.fileno()), "w", encoding="utf-8", buffering=1
    )
    devnull = os.open(os.devnull, os.O_WRONLY)
    try:
        os.dup2(devnull, sys.stdout.fileno())
        os.dup2(devnull, sys.stderr.fileno())
    finally:
        os.close(devnull)
    return protocol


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


def main() -> None:
    global _protocol_stream
    _protocol_stream = _isolate_protocol_stream()
    namespace = fresh_namespace()
    send({"event": "ready", "pid": os.getpid()})

    for line in sys.stdin:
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

        stdout = io.StringIO()
        stderr = io.StringIO()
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
            send(
                {
                    "event": "done",
                    "id": request.get("id"),
                    "ok": False,
                    "stdout": stdout.getvalue(),
                    "stderr": stderr.getvalue(),
                    "error": type(exc).__name__,
                    "message": str(exc),
                    "traceback": traceback.format_exc(limit=5),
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
                }
            )


if __name__ == "__main__":
    main()
