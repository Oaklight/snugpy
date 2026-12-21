# FAQ

## Is SnugPy a new Python implementation?

No. It builds CPython 3.14.9. `sys.implementation.name` is `cpython`, the
C-extension ABI is the CPython 3.14 ABI, and wheels use `cp314` tags.

## Does `pip install snugpy` install the Python runtime?

No. The PyPI package is the build and measurement CLI. Use a distribution
archive or a Docker image for the runtime. See [Installation](../getting-started/installation.md).

## Which distribution should I use?

- `headless` for pip, venv, headers, and general use.
- `runtime` for an application image with preinstalled packages.
- `runtime-nano` when image size matters more than first-import cost.
- `micro` or `nano` when `site-packages` is not needed.
- `test` only for compatibility testing and full-CPython comparison.

See [Choose a distribution](../getting-started/distributions.md).

## Why does my runtime have no pip?

`micro`, `nano`, `runtime`, and `runtime-nano` remove pip and `ensurepip`.
Install packages during image construction, or use `headless` when you need
pip and venv. See [pip and venv](../guides/pip-venv.md).

## Can SnugPy replace Python in a conda environment?

Not in 0.1.0. A conda package named `snugpy` does not satisfy dependencies on
`python` or `python_abi`. Use `python -m pip install snugpy` for the CLI, and
use an archive or image for the runtime. See [Conda](../guides/conda.md).

## Is SnugPy a security sandbox?

No. It does not filter syscalls or impose resource limits. `static-lean` is
non-PIE. Use a container or VM as the security boundary. See
[Security and sandbox limits](../concepts/security.md).

## Why is `runtime-nano` startup slower?

It removes `__pycache__`, so modules compile on first import. Use `runtime`
when startup latency matters more than image size. The measured difference is
workload- and filesystem-dependent; SnugPy does not publish a universal
startup penalty.

## Does SnugPy support PyTorch?

The `size` and `static` profiles passed real PyTorch 2.11.0+cu128 H100
matmul, backward, and optimizer checks on `rbh101`. The audited `lean` build
failed at `import torch` because it removed docstrings. An isolated rebuild
with docstrings passed, and that configuration is now in the local `main`
working tree. `static-lean` still removes docstrings; its torch support is not
tested. See [PyTorch on H100](../guides/torch-h100.md).

## Is the CPython JIT enabled?

No. No SnugPy profile enables `--enable-experimental-jit`. The JIT experiment
is ongoing and has no verified result. See [JIT experiment](../guides/jit.md).

## Is the runtime really 29 KB?

No. The `core_stripped_bytes` metric counts the launcher and the
`libpython3.so` linker shim. It misses `libpython3.14.so.1.0`, which is the
actual shared runtime. For the remote `size` build, the interpreter plus
libpython was 25,910,656 bytes unstripped and 4,949,952 bytes stripped. Use
installed and archive sizes for distribution comparisons. See
[Benchmarks](../guides/benchmarks.md).

## Why did `headed` packaging fail on `rbh101`?

The build environment had Tk but no X11 headers, so CPython did not build
`_tkinter`. `_dbm` was also missing because the ndbm header was absent. These
failures affected every profile on that host. `headless` intentionally
excludes Tk and passes its own smoke.

## Why was `package.json` missing after a packaging failure?

At the audited commit, the packager wrote metadata only after all selected
variants finished, so a `headed` smoke failure discarded successful variant
metadata. The local `main` working tree now records each variant's status,
writes `package.json` with a `failures` list, and returns 1 when a selected
variant fails. See [Package artifacts](../guides/package.md).

## Are macOS and Windows artifacts supported?

They are CI-verified, not release-approved. macOS archives reference Homebrew
dylibs by absolute path. Windows artifacts are `tar.xz` layouts, not
installers. See [Compatibility](../concepts/compatibility.md).

## Why are the documentation branches orphan branches?

`docs_en` and `docs_zh` each have a single-root history unrelated to `main`.
That is intentional: the sites have independent version histories and are
mounted as worktrees. ReadTheDocs builds them with the existing `zensical`
configuration. Rewriting or rebasing them onto `main` would not improve the
ReadTheDocs build and would risk the published history, so the branches are
preserved.

## How do I build the documentation?

From either documentation worktree:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
zensical build
```

The output is `site/`. Keep `docs_en` and `docs_zh` in sync.

## Where are the benchmark logs?

The CI snapshot is `results/report.md` in `main`. The 2026-12-19 remote audit
logs are on `rbh101` under `~/projects/snugpy-rbh101/repo/logs/`. See
[Verification evidence](verification.md).
