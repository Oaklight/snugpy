# Architecture

SnugPy is a Python package that drives CPython builds. The `snugpy` command
resolves configuration, builds one isolated cell, validates it, packages it,
and measures it. The runtime archives contain CPython, not the SnugPy tooling.

## Pipeline

```text
configs/*.toml
      |
      v
Config.resolve(version, profile, target) -> BuildSpec
      |
      v
source.verify -> copy to work/ -> configure/PCbuild -> make -> install to out/
      |
      v
validate: smoke + ABI + zerodep (+ CPython regression in full mode)
      |
      v
package: copy prefix -> strip -> per-distribution archives in dist/
      |
      v
measure: size, external libraries, startup, RSS, workloads
      |
      v
report: results/summary.csv and results/report.md
```

A build cell is the tuple `(version, profile, target)`. Each cell has separate
source, work, prefix, result, and archive paths, so one profile cannot
overwrite another.

## Modules

| Module | Responsibility |
| --- | --- |
| `snugpy_build/cli.py` | `argparse` commands and exit codes |
| `snugpy_build/config.py` | Loads and validates the five TOML files; resolves a `BuildSpec` |
| `snugpy_build/profiles.py` | Compiler/configure/link flags and environment construction |
| `snugpy_build/distributions.py` | Distribution exclude patterns and smoke imports |
| `snugpy_build/source.py` | Downloads CPython and zerodep, verifies SHA-256/commit, safe extraction |
| `snugpy_build/build.py` | Isolated configure or MSVC `PCbuild` build, install, rpath setup |
| `snugpy_build/validate.py` | Smoke gates, C extension ABI gate, zerodep, full regression |
| `snugpy_build/package.py` | Stripped staging tree, deterministic archives, extracted smoke tests |
| `snugpy_build/metrics.py` | Size accounting, external libraries, startup, RSS, workloads |
| `snugpy_build/report.py` | Aggregates cell metadata into the matrix report |
| `snugpy_build/paths.py` | Canonical paths for one cell |
| `snugpy_build/resources.py` | Locates bundled configuration in a wheel or a checkout |

## Configuration

| File | Contents |
| --- | --- |
| `configs/versions.toml` | CPython version, tag, URL, SHA-256, Git commit, source directory; zerodep pin |
| `configs/targets.toml` | Platform, architecture, runner, container, build backend, apt packages |
| `configs/profiles.toml` | Compiler, configure flags, C/C++/linker flags, external-library mode |
| `configs/distributions.toml` | Default variant, per-variant exclude patterns, smoke imports |
| `configs/release-selection.toml` | Reviewed release approval per version and target |

The loader rejects malformed pins, unknown platforms or backends, path
traversal in distribution excludes, and missing default distributions. It
accepts the CPython version as `3.14`, `3.14.9`, or `v3.14.9`.

The wheel installs the TOML files under `share/snugpy/configs`. When the CLI
runs outside a checkout, it uses that bundled configuration and writes outputs
under the current directory. When `configs/versions.toml` exists in the
current directory, the CLI uses that checkout instead.

## Build backends

`configure` targets run CPython's `configure`, `make`, and `make install`.
`windows-x86_64` uses `PCbuild/build.bat` and `PC/layout` with MSVC. The same
`BuildSpec` drives both paths.

For ELF installs, the build sets `RUNPATH` to `$ORIGIN/../lib`. The shared
profiles therefore find `libpython3.14.so.1.0` relative to the prefix. The
small `libpython3.so` linker name is not the runtime library.

## Validation model

Smoke mode runs the runtime checks and the ABI gate. Full mode also runs the
CPython regression suite and the pinned `zerodep` tests. `eligible` is true
only in full mode when no gate failed or was skipped. The release workflow
requires `eligible: true` for the approved cell.

## Packaging model

The packager copies the prefix once, strips the staging copy, and derives all
selected variants from that same tree. Exclude patterns match path components;
a pattern that matches a directory removes everything below it. Windows
`Lib`, `DLLs`, and `Scripts` paths are mapped to the POSIX layout before
matching.

Archives are deterministic for the same staging tree and compressor. They
contain one top-level directory plus the CPython PSF license and the
third-party license inventory. Each archive is extracted to a temporary
directory and smoke-tested before its metadata is recorded.

See [Runtime model](runtime-model.md) for profiles and distributions, and
[Verification evidence](../reference/verification.md) for measured results.
