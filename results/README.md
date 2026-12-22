# Experiment records — CPython 3.14.9

Use [the December integration status](../docs/STATUS_20261221.md) for the
cross-profile release-gate matrix. This directory indexes the historical
measurements; measurements are not reruns against the current main.

| Record | Scope |
| --- | --- |
| [report.md](report.md), [summary.csv](summary.csv) | 0.1.0 historical CI measurements (host A); retain unchanged |
| [rbh101 supplementary evidence](rbh101-20261219-21.md) | Host B, baseline and profile package/runtime/CUDA checks; includes alternative size measurements |
| [JIT](../docs/research/JIT_20261221.md) | Same-binary JIT on/off and profile overhead |
| [Monty](../docs/research/MONTY_VS_SNUGPY_20261221.md), [benchmark summary](../benchmarks/monty_agent/results/summary.md) | Agent workloads and reproducible methodology |
| [Warm worker](../benchmarks/warm_worker/results/summary.md), [system control](../benchmarks/warm_worker/results/summary-system.md) | Cold/warm execution |
| [Sandbox](../docs/research/SANDBOX_PROTOTYPE_20261221.md) | Experimental Linux isolation, limitations, probe results |
| [Audit](../docs/audit/AUDIT_20261219.md) | Earlier audit findings |

Do not mix unstripped build prefixes, stripped installed distributions,
compressed archives, or the launcher alone. Shared builds count the loaded
libpython plus launcher. Compare performance only within a controlled host
and configuration. Missing full regression or ABI evidence is not a pass.
The historical private raw logs, dirty patches and superseded branch snapshots
are archived separately from public source; they are not release artifacts.
