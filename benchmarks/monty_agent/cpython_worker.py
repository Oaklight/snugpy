#!/usr/bin/env python3
"""Minimal persistent CPython execution worker for the benchmark.

Line-delimited JSON over stdin/stdout. This is deliberately small: it shows
what a thin CPython wrapper costs. It is NOT a security boundary.

Parent -> worker:
  {"id": 1, "op": "exec", "code": "..."}
  {"id": 2, "op": "host_result", "call_id": 7, "ok": true, "value": ...}
  {"id": 3, "op": "setup_host", "names": ["host_add", ...]}
  {"id": 4, "op": "shutdown"}
Worker -> parent:
  {"event": "ready", "pid": ...}
  {"event": "host_call", "call_id": 7, "name": "host_add", "args": [...]}
  {"event": "done", "id": 1, "ok": true, "stdout": "...", "error": ...}
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import traceback


def send(message: dict) -> None:
    # The protocol channel is the original stdout. Sandbox code runs under
    # contextlib.redirect_stdout, so sys.stdout is not safe here.
    sys.__stdout__.write(json.dumps(message, separators=(",", ":")) + "\n")
    sys.__stdout__.flush()


class HostCallable:
    def __init__(self, name: str) -> None:
        self.name = name

    def __call__(self, *args):
        send(
            {
                "event": "host_call",
                "call_id": next_call_id(),
                "name": self.name,
                "args": list(args),
            }
        )
        line = sys.stdin.readline()
        if not line:
            raise RuntimeError("host closed the worker pipe")
        reply = json.loads(line)
        if not reply.get("ok"):
            raise RuntimeError(reply.get("error", "host call failed"))
        return reply.get("value")


_call_counter = 0


def next_call_id() -> int:
    global _call_counter
    _call_counter += 1
    return _call_counter


def main() -> None:
    namespace: dict = {"__name__": "__main__"}
    send({"event": "ready", "pid": os.getpid()})
    for line in sys.stdin:
        request = json.loads(line)
        op = request.get("op")
        if op == "shutdown":
            return
        if op == "setup_host":
            for name in request["names"]:
                namespace[name] = HostCallable(name)
            send({"event": "done", "id": request["id"], "ok": True, "stdout": ""})
            continue
        if op == "set_inputs":
            namespace.update(request["values"])
            send({"event": "done", "id": request["id"], "ok": True, "stdout": ""})
            continue
        if op != "exec":
            send(
                {
                    "event": "done",
                    "id": request.get("id"),
                    "ok": False,
                    "error": "ProtocolError",
                    "message": f"unknown op {op}",
                }
            )
            continue
        stdout = io.StringIO()
        stderr = io.StringIO()
        try:
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                exec(compile(request["code"], "<bench>", "exec"), namespace)
            send(
                {
                    "event": "done",
                    "id": request["id"],
                    "ok": True,
                    "stdout": stdout.getvalue(),
                    "stderr": stderr.getvalue(),
                }
            )
        except BaseException as exc:  # the parent classifies it
            send(
                {
                    "event": "done",
                    "id": request["id"],
                    "ok": False,
                    "stdout": stdout.getvalue(),
                    "stderr": stderr.getvalue(),
                    "error": type(exc).__name__,
                    "message": str(exc),
                    "traceback": traceback.format_exc(limit=3),
                }
            )


if __name__ == "__main__":
    main()
