# CLI and Make targets

## `snugpy` CLI

| Command | Action |
| --- | --- |
| `snugpy list` | List configured versions, targets, profiles, and distributions |
| `snugpy paths VERSION PROFILE TARGET` | Print canonical paths for one build cell |
| `snugpy fetch VERSION` | Fetch and verify the pinned CPython source |
| `snugpy build VERSION PROFILE TARGET` | Build one isolated profile |
| `snugpy test VERSION PROFILE TARGET` | Run smoke or full compatibility gates |
| `snugpy measure VERSION PROFILE TARGET` | Measure size, dependencies, startup, and RSS |
| `snugpy package VERSION PROFILE TARGET` | Create and verify distribution archives |
| `snugpy report` | Aggregate metrics into `summary.csv` and `report.md` |
| `snugpy deps` | Print apt packages for a target |

Useful flags:

```bash
snugpy fetch 3.14 --zerodep
snugpy build 3.14 static-lean linux-x86_64 --jobs 8
snugpy test 3.14 static-lean linux-x86_64 --full --network
snugpy package 3.14 static-lean linux-x86_64 --distribution runtime-nano
snugpy measure 3.14 static-lean linux-x86_64 --runs 20
```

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
| `make report` | Write `results/summary.csv` and `results/report.md` |
| `make matrix` | Run all seven profiles without stopping on unrelated failures |
| `make images PROFILE=static-lean IMAGE_TAG=0.1.0` | Build the runtime images locally |
| `make publish-images PROFILE=static-lean IMAGE_TAG=0.1.0` | Build, smoke-test, and push images |
| `make clean` | Remove `work/`, `out/`, and `dist/` |

Direct scripts accept `VERSION`, `TARGET`, and `PROFILE` as positional
arguments.

## Native build cells

| Target | Runner | Profile | Backend |
| --- | --- | --- | --- |
| `linux-x86_64` | `ubuntu-24.04` / Debian 12 container | `static-lean` | `configure` |
| `linux-arm64` | `ubuntu-24.04-arm` / Debian 12 container | `static-lean` | `configure` |
| `macos-arm64` | `macos-15` | `macos-static` | `configure` |
| `macos-x86_64` | `macos-15-intel` | `macos-static` | `configure` |
| `windows-x86_64` | `windows-2025` | `windows-release` | `pcbuild` |
