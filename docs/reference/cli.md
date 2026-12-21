# CLI and Make targets

## `snugpy` CLI

The CLI entry point is `snugpy = snugpy_build.cli:main`. It requires Python
3.10 or newer. The runtime it builds is a separate CPython 3.14.9 artifact.

| Command | Action |
| --- | --- |
| `snugpy list` | List configured versions, targets, profiles, and distributions |
| `snugpy paths VERSION PROFILE TARGET` | Print canonical paths for one build cell |
| `snugpy fetch VERSION [--target TARGET] [--zerodep] [--force]` | Fetch and verify the pinned CPython source |
| `snugpy build VERSION PROFILE TARGET [--jobs N] [--no-clean] [--dry-run]` | Build one isolated profile |
| `snugpy test VERSION PROFILE TARGET [--smoke\|--full] [--network] [--no-zerodep] [--jobs N]` | Run smoke or full compatibility gates |
| `snugpy measure VERSION PROFILE TARGET [--runs N] [--skip-perf]` | Measure size, dependencies, startup, and RSS |
| `snugpy package VERSION PROFILE TARGET [--distribution NAME ...]` | Create and verify distribution archives |
| `snugpy report` | Aggregate metrics into `summary.csv` and `report.md` |
| `snugpy deps [--target TARGET]` | Print the apt packages for a target |

`VERSION` accepts the configured key, full version, or tag: `3.14`, `3.14.9`,
or `v3.14.9`. `TARGET` defaults to the first configured target for commands
that make it optional.

Examples:

```bash
snugpy fetch 3.14 --zerodep
snugpy build 3.14 static-lean linux-x86_64 --jobs 8
snugpy build 3.14 static-lean linux-x86_64 --dry-run
snugpy test 3.14 static-lean linux-x86_64 --full --network
snugpy test 3.14 static-lean linux-x86_64 --smoke --no-zerodep
snugpy package 3.14 static-lean linux-x86_64 --distribution runtime-nano
snugpy measure 3.14 static-lean linux-x86_64 --runs 20
snugpy deps --target linux-x86_64
```

`test` returns a nonzero status when a gate fails. In full mode it also
returns nonzero when the cell is not eligible.

`package` builds all seven variants when `--distribution` is omitted. Repeat
the flag to select several variants. A failed variant keeps its archive and
metadata; the command returns nonzero when any selected variant failed.

## Make targets

| Command | Action |
| --- | --- |
| `make conda` | Create or update the conda toolchain |
| `make lock` | Write `conda-linux-64.lock` from the current prefix |
| `make check` | Unit tests, `compileall`, ShellCheck, and `shfmt -d` |
| `make fetch` | Verify and extract pinned CPython and zerodep sources |
| `make build PROFILE=size` | Build one isolated profile |
| `make test PROFILE=size` | Run smoke and ABI gates |
| `make test-full PROFILE=size` | Run full CPython and zerodep gates |
| `make measure PROFILE=size RUNS=20` | Collect size, startup, RSS, and workload data |
| `make package PROFILE=size` | Create stripped archives for every distribution |
| `make package PROFILE=size DISTRIBUTION=runtime-nano` | Create and test one distribution |
| `make report` | Write `results/summary.csv` and `results/report.md` |
| `make matrix` | Run all seven Linux profiles without stopping on unrelated failures |
| `make images PROFILE=static-lean IMAGE_TAG=0.1.0` | Build the runtime images locally |
| `make publish-images PROFILE=static-lean IMAGE_TAG=0.1.0` | Build, smoke-test, and push images |
| `make clean` | Remove `work/`, `out/`, and `dist/` |

Direct scripts accept `VERSION`, `PROFILE`, and `TARGET` as positional
arguments.

## Native build cells

| Target | Runner | Profile | Backend |
| --- | --- | --- | --- |
| `linux-x86_64` | `ubuntu-24.04` / Debian 12 container | `static-lean` | `configure` |
| `linux-arm64` | `ubuntu-24.04-arm` / Debian 12 container | `static-lean` | `configure` |
| `macos-arm64` | `macos-15` | `macos-static` | `configure` |
| `macos-x86_64` | `macos-15-intel` | `macos-static` | `configure` |
| `windows-x86_64` | `windows-2025` | `windows-release` | `pcbuild` |
