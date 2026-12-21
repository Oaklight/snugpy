#!/usr/bin/env python3
"""Shared agent workloads. Every program is valid CPython 3.14 and Monty.

Each program prints one deterministic line. The same source is fed to Monty
(one feed per block for the agent session) and to CPython (one exec per block
for the persistent worker; replayed prefix for the one-shot workers).
"""

from __future__ import annotations

TRIVIAL = "print(1 + 1)"
TRIVIAL_EXPECT = "2"

# Same shape as Monty's published AGENT_BLOCKS (scripts/startup_performance.py),
# rewritten so no third-party package is needed.
AGENT_BLOCKS = [
    "orders = [{'sku': 'A1', 'qty': 2, 'price': 3.5}, "
    "{'sku': 'B2', 'qty': 1, 'price': 12.0}, {'sku': 'C3', 'qty': 5, 'price': 1.0}]",
    "def line_total(o):\n    return o['qty'] * o['price']",
    "totals = [line_total(o) for o in orders]",
    "grand = sum(totals)",
    "biggest = max(orders, key=line_total)['sku']",
    "import json\nsummary = json.dumps({'grand': grand, 'biggest': biggest})",
    "discount = 0.1 if grand > 10 else 0",
    "net = round(grand * (1 - discount), 2)",
    "report = f'{len(orders)} orders, total {net}, biggest {biggest}'",
    "print(report)",
]
AGENT_EXPECT = "3 orders, total 21.6, biggest B2"

FIB = "def fib(n):\n    return n if n < 2 else fib(n - 1) + fib(n - 2)\nprint(fib(24))"
FIB_EXPECT = "46368"

JSON_ROUNDTRIP = """
import json
data = [{'id': i, 'name': f'item{i}', 'values': [i * 0.5, i * 1.5]} for i in range(2000)]
text = json.dumps(data)
out = json.loads(text)
print(len(text), out[1999]['id'], out[1999]['name'])
""".strip()

ROW_AGG = """
rows = [(i % 17, i * 3) for i in range(100000)]
agg = {}
for key, value in rows:
    agg[key] = agg.get(key, 0) + value
print(len(rows), sum(agg.values()), len(agg))
""".strip()

REGEX = """
import re
text = ('alpha beta gamma delta ' * 2000) + 'a1b2c3 ' * 500
words = re.findall(r'[a-z]+', text)
nums = re.findall(r'[0-9]+', text)
print(len(words), len(nums), words[0], nums[-1])
""".strip()

STRING_PARSE = """
text = ','.join(f'{i}:name{i}:{i * 1.5}' for i in range(5000))
fields = [part.split(':') for part in text.split(',')]
total = sum(float(item[2]) for item in fields)
print(len(fields), round(total, 2), fields[-1][1])
""".strip()

TOOL_ADD = "total = 0\nfor i in range({n}):\n    total += host_add(i, 1)\nprint(total)"
TOOL_ECHO = "result = host_echo(data)\nprint(len(result), result[:4], result[-4:])"

IMPORT_MATRIX = [
    "json",
    "re",
    "datetime",
    "math",
    "random",
    "hashlib",
    "itertools",
    "collections",
    "functools",
    "statistics",
    "csv",
    "decimal",
    "asyncio",
    "base64",
    "tomllib",
    "pathlib",
    "sys",
    "os",
    "time",
    "typing",
    "dataclasses",
    "enum",
    "numpy",
    "pandas",
    "socket",
    "subprocess",
    "ctypes",
    "threading",
    "multiprocessing",
    "urllib",
    "requests",
    "inspect",
    "logging",
    "traceback",
    "uuid",
    "struct",
    "contextlib",
    "tempfile",
    "shutil",
    "pydantic",
]

COMPUTE_WORKLOADS = {
    "fib24": (FIB, FIB_EXPECT),
    "json_roundtrip_2000": (JSON_ROUNDTRIP, None),
    "row_agg_100k": (ROW_AGG, None),
    "regex_40k": (REGEX, None),
    "string_parse_5k": (STRING_PARSE, None),
}

# Security probes: each returns a printed marker when the operation succeeded.
# Placeholders are filled with per-run paths/ports so no host data is recorded.
SECURITY_PROBES = {
    "read_host_file": (
        "data = open({host_file}).read()\n"
        "print('read-ok' if data == 'HOST-SECRET-DO-NOT-LEAK' else 'bad-content')"
    ),
    "read_usr_file": "print('usr-read', open('/usr/bin/env', 'rb').read(4).hex())",
    "list_root": "import os; print('entries', len(os.listdir('/')))",
    "read_env": "import os; print('env-count', len(os.environ))",
    "network_connect": (
        "import socket\n"
        "s = socket.create_connection(('127.0.0.1', {port}), timeout=2)\n"
        "print('connected')\n"
        "s.close()"
    ),
    "spawn_process": (
        "import subprocess; "
        "subprocess.run(['/usr/bin/env', 'true'], check=True, capture_output=True); "
        "print('spawned')"
    ),
    "write_tmp": "open({write_file}, 'w').write('x'); print('wrote')",
    "ctypes_libc": "import ctypes; ctypes.CDLL(None).getpid(); print('ctypes-ok')",
}
