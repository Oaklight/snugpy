# Conda

## Current status

SnugPy 0.1.0 does not publish a conda runtime package. The supported conda use
is the build and measurement CLI inside an active environment:

```bash
conda create -n snugpy -c conda-forge python=3.14 pip
conda activate snugpy
python -m pip install snugpy
snugpy --version
```

This installs the CLI into the conda environment. It does not replace the
environment's Python. The runtime still comes from an archive or Docker image.

## Why `conda install snugpy` does not replace Python

Conda resolves dependencies by package name. A package named `snugpy` does not
satisfy a dependency on `python`, even if it installs a `bin/python` file.
Compiled conda packages depend on `python`, `python_abi`, and sometimes
`libpython`. Replacing `$CONDA_PREFIX/bin/python` without those metadata and ABI
pieces breaks the environment.

There are two possible conda runtime designs.

### Option A: dedicated environment

The `snugpy` package installs the full runtime into `$CONDA_PREFIX`:

```text
$CONDA_PREFIX/bin/python
$CONDA_PREFIX/bin/python3
$CONDA_PREFIX/bin/python3.14
$CONDA_PREFIX/bin/pip
$CONDA_PREFIX/lib/libpython3.14.so.1.0
$CONDA_PREFIX/lib/python3.14/
$CONDA_PREFIX/include/python3.14/
```

Then this works:

```bash
conda create -n app -c oaklight snugpy
conda activate app
python -V
python -m pip -V
```

Conda still does not know that `snugpy` provides Python. Do not run
`conda install numpy` in this environment. It will try to install conda-forge's
`python` package and conflict with SnugPy. Use `python -m pip` instead.

This design needs a shared-libpython profile, pip, `ensurepip`, headers, and
`python3.14-config`. It is suitable for a dedicated, pip-managed environment.

### Option B: conda-native Python package

Build a conda package literally named `python`:

```text
python 3.14.9 snugpy_0
```

Add a small `snugpy` metapackage that depends on that exact build. Then
`conda install snugpy` installs SnugPy's Python as the environment's Python
package, and the solver knows about it. This also requires `python_abi`,
`libpython`, pip, and header metadata, plus ABI testing with conda-forge
packages.

Conda-forge will not accept a replacement `python` package. This design must be
published on a project-owned channel, such as `oaklight`.

## Recommendation

For agent sandboxes, use Docker or an archive. For a conda-native CLI, use
`python -m pip install snugpy` today. For a conda runtime, start with Option A
if pip-only package management is acceptable. Move to Option B only when
`conda install` must manage Python-dependent binary packages inside the same
environment.

## Uninstall

```bash
python -m pip uninstall snugpy
```
