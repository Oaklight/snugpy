# Developer guide

## Repository layout

```text
configs/         Version, target, profile, distribution, release selection
snugpy_build/    CLI and build/validate/package/measure/report modules
scripts/         Shell entry points and conda environment setup
tests/           Unit tests, runtime smoke test, C ABI smoke module
benchmarks/      CPU and I/O workloads
docker/          Debian, distroless, and scratch runtime images
.github/         CI, native builds, benchmark, and release workflows
results/         Per-cell metadata and the tracked summary report
sources/         Verified CPython and zerodep sources (ignored)
work/            Per-cell build trees (ignored)
out/            Per-cell install prefixes (ignored)
dist/            Distribution archives (ignored)
```

The documentation sites are separate orphan branches mounted as `docs_en/`
and `docs_zh/` worktrees.

## Development environment

```bash
./scripts/setup-conda.sh "$HOME/ml_lab/envs/snugpy"
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate "$HOME/ml_lab/envs/snugpy"
./scripts/check-deps.sh
```

The environment contains Python 3.12, GCC, Clang, `lld`, binutils, `patchelf`,
`hyperfine`, GNU `time`, ShellCheck, `go-shfmt`, and CPython's optional-library
dependencies. `SNUGPY_CONDA_PREFIX` takes precedence over `CONDA_PREFIX`.
SnugPy discards conda's activation compiler flags and applies only the
selected profile flags plus the required include and library paths.

## Checks

```bash
make check
```

This runs:

- `python -m unittest discover -s tests -v`
- `python -m compileall -q snugpy_build tests benchmarks`
- ShellCheck on `scripts/*.sh`, `install.sh`, and `uninstall.sh`
- `shfmt -d` on the same scripts

The 59 unit tests cover configuration validation, profile flags, distribution
excludes, path traversal rejection, deterministic archives, license staging,
metrics parsing, and report generation. They do not build CPython.

Runtime checks are separate:

```bash
./scripts/test.sh 3.14 <profile> linux-x86_64 --smoke
./scripts/test.sh 3.14 static-lean linux-x86_64 --full --network
```

Full mode runs the CPython regression suite and the pinned zerodep tests.
`eligible` requires full mode with no failed or skipped gates. Smoke mode is
not a release gate.

## Change configuration

Add a profile in `configs/profiles.toml`:

```toml
[profiles.example]
description = "What this profile tests"
cc = "clang"
cxx = "clang++"
configure = ["--enable-shared", "--with-ensurepip=install"]
cflags = "-Oz"
cppflags = ""
cxxflags = ""
ldflags = ""
experimental = true
```

`external_libs` defaults to the toolchain environment. Set
`external_libs = "system"` only for a target with a documented system-library
environment.

Add a distribution in `configs/distributions.toml`:

```toml
[variants.example]
description = "What this variant keeps"
exclude = [
  "lib/python*/test",
  "lib/python*/ensurepip",
]
smoke_imports = ["ssl", "sqlite3", "ctypes", "json", "asyncio"]
```

Exclude patterns are prefix-relative, use `/`, and must not contain `..` or
absolute paths. A pattern that matches a directory excludes its contents.
Windows `Lib`, `DLLs`, and `Scripts` are normalized to the POSIX layout before
matching. Add unit tests for every new exclude rule.

Add a target in `configs/targets.toml` with a supported platform
(`linux`, `macos`, `windows`), architecture (`x86_64`, `arm64`, `aarch64`),
runner, and build backend (`configure` or `pcbuild`). `pcbuild` is valid only
for Windows.

Add a CPython version in `configs/versions.toml` with a full HTTPS URL,
64-character SHA-256, 40-character Git commit, and a relative `source_dir`.
Do not change the existing pin to a different archive without a new version
key and a release decision.

## Build and package commands

```bash
python -m snugpy_build.cli list
python -m snugpy_build.cli paths 3.14 static-lean linux-x86_64
python -m snugpy_build.cli build 3.14 static-lean linux-x86_64 --dry-run
python -m snugpy_build.cli build 3.14 static-lean linux-x86_64 --jobs "$(nproc)"
python -m snugpy_build.cli test 3.14 static-lean linux-x86_64 --smoke
python -m snugpy_build.cli package 3.14 static-lean linux-x86_64 \
  --distribution headless --distribution runtime-nano
python -m snugpy_build.cli measure 3.14 static-lean linux-x86_64 --runs 10
python -m snugpy_build.cli report
```

When `--distribution` is omitted, `package` builds all seven configured
variants. This differs from the short help text in some Makefile output; the
implementation is the source of truth.

## Release process

`.github/workflows/release.yml`:

1. Verifies the CPython version pin and the approved release selection.
2. Builds `static-lean` in `debian:bookworm`.
3. Runs `test --full --network --jobs 1` and requires `eligible: true`.
4. Packages and measures all distributions.
5. Runs `scripts/check-abi.sh`.
6. Publishes the CLI to PyPI, pushes Docker images, and creates the GitHub
   Release with archives, checksums, and the report.

The workflow requires `PYPI_API_TOKEN`, `DOCKERHUB_USERNAME`, and
`DOCKERHUB_TOKEN`. Do not publish from a local build unless the same gates
passed. `release-selection.toml` approves only `static-lean` on
`linux-x86_64`.

## Documentation workflow

The documentation branches are orphan branches with their own root commits.
Do not rebase them onto `main` and do not rewrite their history for hosting.
They already contain the Zensical and ReadTheDocs configuration.

```bash
# From the main checkout
git worktree add docs_en docs_en
git worktree add docs_zh docs_zh

# Edit both sites, then in each worktree:
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
zensical build
```

Keep page structure and facts synchronized. Commit each branch separately
with explicit paths. Push only after both builds pass.

## Commit conventions

- Use branch prefixes such as `feature/`, `fix/`, `docs/`, `refactor/`, and
  `test/`.
- Stage explicit files. Do not use `git add -A .` or `git add .`.
- Keep commit messages concise and focused on the change.
- Do not add AI co-author trailers.
- Review and test generated changes before committing.

## Known issues to preserve or fix deliberately

- `metrics.py` core accounting misses `libpython3.14.so.1.0`. Fix it with
  tests before changing published core numbers or the Pareto report.
- The audited `package.py` wrote metadata only after all selected variants
  finished. The local `main` working tree now records per-variant status and
  has regression tests for it. Keep the docs and the implementation in sync
  when the fix is published.
- The conda lock is Linux x86-64 only. Do not imply that native macOS or
  Windows builds use it.
- `results/` is a snapshot. Refresh it from a real matrix before making new
  release claims.
- `metrics.py` writes `extension_inventory_diff` as null. There is no
  standard-library inventory gate; do not describe one as implemented.
