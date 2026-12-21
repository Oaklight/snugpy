# PyTorch on H100 (experimental evidence)

Status: verified for the specific remote checks below, not verified for release
artifacts and for `static-lean`. These are compatibility experiments, not
performance benchmarks and not release gates.

## Setup

- Host: `rbh101.cels.anl.gov`, 2026-12-19.
- Wheel: `torch-2.11.0+cu128-cp314-cp314-manylinux_2_28_x86_64.whl`
  (820,329,031 bytes), reused from the pip cache.
- Companion packages: `triton 3.6.0` cp314 and `cuda-bindings 12.9.7` cp314.
  CUDA 12.8 user-space libraries came from an existing environment and were
  copied into the test installs. `pip check` reported no broken requirements.
- GPU: NVIDIA H100 NVL, compute capability `(9, 0)`. `torch.version.cuda` was
  `12.8` and `torch.cuda.is_available()` was true.
- NumPy was not installed. PyTorch emitted a warning; the tested matmul,
  autograd, and optimizer paths did not need it.
- Torch was installed only into `/tmp` test prefixes or venvs. No torch files
  were written into the shared `out/` prefixes.

The GPUs were shared with other work. Timings in the logs are
contention-affected and are not reported here as performance results.

## Results by profile

| Profile | Context | Result | Evidence |
| --- | --- | --- | --- |
| `size` | Base prefix with a `/tmp` package overlay | Pass, exit 0 | 8192x8192 FP32 matmul, loss backward, SGD step; finite output and nonzero gradients/update |
| `size` | Extracted `headless` archive | Pass, exit 0 | Same checks |
| `size` | Isolated venv | Pass, exit 0 | Same checks |
| `static` | Base prefix with a `/tmp` package overlay | Pass, exit 0 | 4096x4096 matmul, backward, SGD step |
| `static` | Isolated venv | Pass, exit 0 | Same checks |
| `lean` at audited commit `baaaf0c` | Base prefix and venv | **Fail** | `import torch` assertion in `torch/distributed/rpc/api.py` |
| `lean` with docstrings restored, isolated rebuild | Base prefix and venv | Pass, exit 0 | Matmul matches CPU reference; backward matches; SGD changes parameters |
| `lean` in current local `main` | Any | **Not re-run** | The merged config matches the isolated fix; the H100 evidence is from that isolated rebuild |
| `static-lean` | Any | **Not tested** | The current config still sets `--without-doc-strings` |

For `size`, all three contexts reported `matmul_finite=true` and
`optimizer_step_ok=true`. `nvidia-smi` sampling showed the test processes on
the assigned GPU.

For `static`, the interpreter was the static-libpython build: `python3.14`
was 25,785,776 bytes unstripped and 4,857,280 bytes after
`strip --strip-unneeded`. `Py_ENABLE_SHARED=0`, and `libpython3.14.a` was
40,980,054 bytes. This is the `static` profile, not `static-lean`.

## The `lean` failure and candidate fix

At the audited commit, the `lean` profile passed `--without-doc-strings` to
CPython configure. The resulting interpreter compiled Python code with
`WITH_DOC_STRINGS=0`, including torch modules at import time. Torch 2.11's RPC
module requires method docstrings:

```text
File ".../torch/distributed/rpc/api.py", line 533, in <module>
    assert docstring is not None, "RRef user-facing methods should all have docstrings."
AssertionError: RRef user-facing methods should all have docstrings.
```

`python -O` does not work around it; the next line fails with
`AttributeError: 'NoneType' object has no attribute 'replace'`.

An A/B control on the `baseline` interpreter, which keeps docstrings, imported
and ran the same torch stack successfully. The failure is therefore tied to
the build option, not the GPU stack.

The isolated experiment removed only this flag:

```diff
-configure = ["--enable-shared", "--with-ensurepip=install", "--without-doc-strings"]
+configure = ["--enable-shared", "--with-ensurepip=install"]
```

The rebuilt `lean` interpreter reported `WITH_DOC_STRINGS=1`. Torch then
passed in both base and venv contexts. Forward and backward results matched
the CPU reference (`allclose_cpu=true`), and the SGD step changed the
parameters. The `headless` and `nano` package smokes also passed.

The same change is now in the local `main` working tree: `lean` no longer
passes `--without-doc-strings` (commit `ef3aae6`, merged as `47cbfff`). Those
commits were ahead of `origin/main` when this page was written. The H100
result is still the isolated rebuild at `baaaf0c`, not a post-merge CI run.

`static-lean` still sets `--without-doc-strings`; treat torch on that profile
as unverified until it is tested.

## Size measurements from the same experiments

These are file-size measurements, not runtime memory usage.

| Profile | Variant | Installed bytes | Archive bytes | Smoke |
| --- | --- | ---: | ---: | --- |
| `size` | `headless` | 69,695,207 | 11,722,816 | pass |
| `size` | `nano` | 19,419,927 | 4,057,984 | pass |
| `size` | `runtime-nano` | 19,420,046 | 4,061,532 | pass |
| `static` | `headless` | 69,590,609 | 11,715,684 | pass |
| `static` | `nano` | 19,312,237 | 4,057,312 | pass |
| `static` | `runtime-nano` | 19,312,356 | 4,054,016 | pass |
| `lean` (original) | `headless` | 68,410,933 | 11,450,364 | pass |
| `lean` (original) | `nano` | 18,142,293 | 3,792,900 | pass |
| `lean` (docstrings restored) | `headless` | 68,848,902 | 11,542,204 | pass |
| `lean` (docstrings restored) | `nano` | 18,579,335 | 3,874,516 | pass |

The `static` headless archive SHA-256 matched the main `dist` archive
(`1e41986e…c941b`), which is a useful cross-host determinism check for that
artifact.

## Limits of this evidence

- Only H100 NVL was exercised. Other GPU models and CPU-only torch are not
  covered by these logs.
- The wheel and CUDA libraries were assembled from caches and an existing
  environment. This is not a reproducible install recipe.
- No throughput, latency, or memory-efficiency claim is made.
- No torch test is part of the SnugPy release workflow.
- `headed` packaging failed on the remote host because the build environment
  lacked X11 headers. That is a host toolchain gap, not a torch result.

## Source logs

On `rbh101`:

```text
~/projects/snugpy-rbh101/repo/logs/snugpy-size-report.md
~/projects/snugpy-rbh101/repo/logs/snugpy-size-torch.log
~/projects/snugpy-rbh101/repo/logs/snugpy-static-torch.log
~/projects/snugpy-rbh101/repo/logs/snugpy-lean-report.md
~/projects/snugpy-rbh101/repo/logs/snugpy-lean-torch.log
```

See [Verification evidence](../reference/verification.md) for the non-torch
checks and [Benchmarks](benchmarks.md) for the CI size data.
