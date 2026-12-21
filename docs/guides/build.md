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
`environment.yml`. Set `SNUGPY_CONDA_USE_LOCK=0` to force the YAML path. The
lock is Linux x86-64 only.

To use the environment without activating it, which is how CI runs builds:

```bash
export SNUGPY_CONDA_PREFIX="$HOME/ml_lab/envs/snugpy"
export PATH="$SNUGPY_CONDA_PREFIX/bin:$PATH"
```

`SNUGPY_CONDA_PREFIX` takes precedence over `CONDA_PREFIX`. Conda activation
exports optimized and hardened `CFLAGS`, `CPPFLAGS`, and `LDFLAGS`; SnugPy
discards those values and supplies only the selected profile flags plus the
required include and library paths. This keeps `baseline` and the size
profiles comparable.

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

A build cell is the tuple of version, profile, and target. Each cell has its
own source tree, build directory, install prefix, logs, and result directory.

Useful CLI forms:

```bash
python -m snugpy_build.cli build 3.14 static-lean linux-x86_64 --dry-run
python -m snugpy_build.cli build 3.14 static-lean linux-x86_64 --no-clean
python -m snugpy_build.cli test 3.14 static-lean linux-x86_64 --full --network
python -m snugpy_build.cli test 3.14 static-lean linux-x86_64 --smoke --no-zerodep
python -m snugpy_build.cli measure 3.14 static-lean linux-x86_64 --skip-perf
```

`--dry-run` prints the resolved source, work, prefix, configure command,
environment, build command, and install command without building.

## Choose a profile

| Profile | Compiler / link | Use |
| --- | --- | --- |
| `baseline` | GCC, shared libpython | Reference build |
| `size` | GCC `-Os`, shared libpython | GCC size optimization |
| `lto` | GCC `-Os`, `--with-lto` | Size plus LTO |
| `static` | GCC `-Os`, static libpython | Static libpython experiment |
| `clang-oz` | Clang `-Oz`, shared libpython | Clang size experiment |
| `lean` | Clang `-Oz`, section GC | Shared size experiment; docstrings restored in current `main` |
| `static-lean` | Clang `-Oz`, static libpython, non-PIE, safe ICF, Debian 12 | Release deployment profile |
| `macos-static` | Clang `-Os`, static libpython | macOS native CI |
| `windows-release` | MSVC `PCbuild` | Windows native CI |

The first seven profiles form the Linux comparison matrix. `macos-static` and
`windows-release` are target-specific profiles. Run the Linux matrix with:

```bash
make matrix
```

The matrix command does not stop on unrelated failures. It caps build jobs at
32. Inspect each cell's result before using it.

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

`eligible` is true only in full mode when no gate failed or was skipped. The
full-mode gates are:

- Version and sysconfig checks
- `ensurepip`, venv creation, and the venv interpreter
- The runtime smoke suite
- C extension ABI compile and import
- Pinned `zerodep` compile, import, and tests
- The CPython regression suite

Smoke tests are not enough for release. The release workflow additionally
packages every distribution, runs `check-abi.sh`, and records measurements,
but those steps are not part of the `eligible` calculation.

There is no standard-library inventory gate in the current code.
`metrics.py` writes `extension_inventory_diff` as null. Do not cite an
inventory diff as release evidence.

See [Verification evidence](../reference/verification.md) for the current
evidence and [Benchmarks](../guides/benchmarks.md) for measured results.
