"""Short agent workloads shared with the Monty comparison benchmark.

These are the same task shapes used by
``benchmarks/monty_agent/workloads.py`` on the ``research/monty-20261221``
branch. They are copied here so this prototype stays self-contained and does
not require Monty. Every program is valid CPython 3.14 and prints one
deterministic line.
"""

from __future__ import annotations

TRIVIAL = "print(1 + 1)"
TRIVIAL_EXPECT = "2"

# Ten stateful REPL turns: an order summary built across turns.
AGENT_BLOCKS = [
    (
        "orders = [{'sku': 'A1', 'qty': 2, 'price': 3.5}, "
        "{'sku': 'B2', 'qty': 1, 'price': 12.0}, "
        "{'sku': 'C3', 'qty': 5, 'price': 1.0}]"
    ),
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

# A slightly larger short task for repeated-task throughput.
REPEAT_TASK = (
    "import json\npayload = json.dumps({{'n': {n}, 'sq': {n} * {n}}})\nprint(payload)"
)
REPEAT_EXPECT = '{{"n": {n}, "sq": {square}}}'
