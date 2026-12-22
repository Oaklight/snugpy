# JIT benchmark workloads

This directory contains the deterministic workloads used by the CPython 3.14.9
JIT experiment. They use only the standard library unless noted otherwise.

## Workloads

- `workloads/agent_task.py` runs a synthetic short coding-agent task: it
  materializes a small repository, applies repeated search/replace edits,
  compiles the changed Python files, and writes a digest. `--repeat 1` is used
  for cold, fresh-process runs; larger values reuse one process for warm runs.
  `workloads/agent_task.json` is the fixture.
- `workloads/pure_python.py` runs six deterministic kernels: loops,
  fibonacci, sort, JSON, objects, and strings. It also probes
  `sys._jit.is_active()` after the kernels.
- `workloads/torch_cuda_check.py` verifies PyTorch CUDA import, matmul,
  autograd, and an optimizer step.
- `workloads/cpu_bound.py` and `workloads/io_bound.py` are the pre-existing
  SnugPy workloads.

## Reproduce on a Linux x86_64 host

The JIT build requires LLVM 19 (`clang`, `llvm-readobj`, and `llvm-objdump`).
`scripts/jit-toolchain.sh` creates an isolated conda prefix at
`$SNUGPY_JIT_TOOLS_PREFIX` (default `/tmp/snugpy-jit-tools`); it does not modify `snugpy-build` or the source tree.
The CPython compiler remains the `gcc`/`g++` from `snugpy-build`.

```bash
cd /path/to/snugpy
./scripts/jit-matrix.sh --runs 21
./scripts/jit-benchmark.sh
SNUGPY_WHEELHOUSE=/path/to/wheels SNUGPY_CUDA_SITE=/path/to/site-packages \
  ./scripts/jit-torch.sh jit
./scripts/jit-torch.sh jit-size
```

`jit-matrix.sh` builds `baseline`, `size`, `jit`, and `jit-size` with at most
32 jobs, then runs smoke checks, CPython `TestSysJIT` and `test_optimizer`,
headless/nano packaging, and standard SnugPy metrics. The script exits nonzero
when a gate fails. On the measured host the only smoke failure is the pre-existing host
toolchain gap (`_tkinter` needs X11 headers; `_dbm` needs an ndbm header). `jit-benchmark.sh` adds the repeated short-agent
and pure-Python measurements and writes:

- `results/v3.14.9/jit-benchmark.json`
- `results/v3.14.9/jit-report.md`

The benchmark compares `jit` and `jit-size` with `PYTHON_JIT=1` and
`PYTHON_JIT=0` (same-binary A/B), and also measures the existing baseline and
size prefixes under `$SNUGPY_EXISTING_ROOT/out` (default: this checkout) when present.
`jit-torch.sh` needs a local wheelhouse (`SNUGPY_WHEELHOUSE`) with the torch,
triton, and cuda-bindings cp314 wheels, and a site-packages
(`SNUGPY_CUDA_SITE`) that has the cu12 `nvidia` wheels installed.

The outputs under `results/v3.14.9/` are ignored by git. The aggregate report
is in `docs/research/JIT_20261221.md`. The JIT profiles are experimental.

## Interpretation

Cold agent wall time includes process startup. Cold task time is measured
inside one fresh process. Warm task time is measured inside a process that
runs repeated tasks. A `sys._jit.is_active()` result of `false` in the agent
task means the sampled topmost frames were not in JIT code; it does not prove
that no executor ran elsewhere. The pure-Python probe is the positive JIT
activation control.
