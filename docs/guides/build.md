# Build from source

## Toolchain

The build toolchain is a conda-forge environment. It contains Python 3.12, GCC
16, Clang 23, `lld`, binutils, `patchelf`, `hyperfine`, GNU `time`, ShellCheck,
`go-shfmt`, and the libraries needed by CPython's optional extensions.

```bash
git clone git@github.com:Oaklight/snugpy.git
cd snugpy

./scripts/setup-conda.sh "$HOME/ml_lab/envs/snugpy"

source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate "$HOME/ml_lab/envs/snugpy"
```

`scripts/setup-conda.sh` prefers `conda-linux-64.lock` for a new prefix. It
falls back to `environment.yml`, and it updates an existing prefix from
`environment.yml`. Set `SNUGPY_CONDA_USE_LOCK=0` to force the YAML path.

To use the environment without activating it, which is how CI runs builds:

```bash
export SNUGPY_CONDA_PREFIX="$HOME/ml_lab/envs/snugpy"
export PATH="$SNUGPY_CONDA_PREFIX/bin:$PATH"
```

`SNUGPY_CONDA_PREFIX` takes precedence over `CONDA_PREFIX`. Conda activation
exports optimized and hardened `CFLAGS`, `CPPFLAGS`, and `LDFLAGS`; SnugPy
discards those values and supplies only the selected profile flags plus the
conda include and library paths.

## Build one cell

```bash
./scripts/check-deps.sh
./scripts/fetch.sh 3.14 --zerodep
./scripts/build.sh 3.14 static-lean linux-x86_64 --jobs "$(nproc)"
./scripts/test.sh 3.14 static-lean linux-x86_64 --smoke
./scripts/package.sh 3.14 static-lean linux-x86_64
./scripts/measure.sh 3.14 static-lean linux-x86_64 --runs 10
./scripts/report.sh
```

A build cell is the tuple of version, profile, and target. Each cell has its own
source tree, build directory, install prefix, logs, and result directory.

## Choose a profile

| Profile | Use |
| --- | --- |
| `baseline` | Reference build |
| `size` | GCC size optimization |
| `lto` | GCC size plus LTO |
| `static` | Static libpython linkage |
| `clang-oz` | Clang size experiment |
| `lean` | Clang size plus docstring and section removal |
| `static-lean` | Release deployment profile |

Run all seven profiles with:

```bash
make matrix
```

The matrix command does not stop on unrelated failures. Inspect each cell's
result before using it.

## Native targets

| Target | Runner | Profile | Backend |
| --- | --- | --- | --- |
| `linux-x86_64` | `ubuntu-24.04` / Debian 12 container | `static-lean` | `configure` |
| `linux-arm64` | `ubuntu-24.04-arm` / Debian 12 container | `static-lean` | `configure` |
| `macos-arm64` | `macos-15` | `macos-static` | `configure` |
| `macos-x86_64` | `macos-15-intel` | `macos-static` | `configure` |
| `windows-x86_64` | `windows-2025` | `windows-release` | `pcbuild` |

```bash
./scripts/build.sh 3.14 static-lean linux-arm64 --jobs "$(nproc)"
./scripts/build.sh 3.14 macos-static macos-arm64 --jobs "$(sysctl -n hw.logicalcpu)"
python -m snugpy_build.cli build 3.14 windows-release windows-x86_64
```

macOS needs Apple's SDK and native code-signing tools. Windows uses MSVC
`PCbuild`. Neither is a supported Docker build target for this project.

## Gates

A profile is release-eligible only after these checks pass:

- CPython regression suite
- pinned `zerodep` tests with network access
- ABI gate
- standard-library inventory check
- smoke tests for every selected distribution
- size, startup, and RSS measurements

Smoke tests are not enough for release. See [Package artifacts](package.md) and
[Version matrix](../reference/version-matrix.md) for the current measured
results.
