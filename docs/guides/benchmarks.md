# Benchmarks and reproducibility

SnugPy measures size, startup, resident memory, and two small workloads. This
page records what the numbers mean, where they came from, and how to reproduce
them. It also records the known measurement defects.

## Data sources

| Source | Date | Scope |
| --- | --- | --- |
| `results/report.md` and `results/summary.csv` | 2026-11-28 | CI matrix on `linux-x86_64`, CPython 3.14.9 |
| CI run `45948508874`, commit `39329e3` | 2026-11 | Six conda-linked profile cells |
| Benchmark run `46067091932`, commit `9e6fc6b` | 2026-11 | `static-lean` release gate, metrics, images |
| Native workflow run `46144504007`, commit `b8e2d8f` | 2026-11 | Four native targets |
| Remote audits on `rbh101`, commit `baaaf0c` | 2026-12-19 | `size`, `static`, and `lean` profiles, including torch |

The checked-in `results/` directory is a snapshot. It is not regenerated for
every commit. Treat it as evidence for the named runs, not as a live dashboard.

## Profile matrix

`Installed` and `Archive` are the default `headless` distribution. Startup is
the median warm-cache `python -c pass` over the configured runs. RSS is the
peak for the same command. These values come from `results/report.md`.

| Profile | Headless installed | Headless archive | Startup | Peak RSS |
| --- | ---: | ---: | ---: | ---: |
| `baseline` | 71,938,414 | 12,364,144 | 9.273 ms | 10,280 KiB |
| `size` | 69,929,173 | 11,752,804 | 9.609 ms | 9,060 KiB |
| `lto` | 69,716,861 | 11,721,212 | 10.716 ms | 8,872 KiB |
| `static` | 69,850,724 | 11,743,108 | 9.944 ms | 8,860 KiB |
| `clang-oz` | 69,796,546 | 11,757,624 | 10.398 ms | 8,736 KiB |
| `lean` | 68,408,095 | 11,453,428 | 10.325 ms | 8,344 KiB |
| `static-lean` | 69,146,001 | 11,396,640 | 13.873 ms | 7,516 KiB |

Only `static-lean` is marked eligible in this snapshot. The other cells are
comparison builds, not approved releases. Startup medians vary by several
milliseconds between CI runs; use them as order-of-magnitude indicators, not
as a stable profile ranking.

## The `core` metric undercounts the runtime

`metrics.py` builds the core file list from names starting with `libpython`
or `python` whose suffix is `.so`, `.dylib`, or `.dll`. On Linux the real
shared runtime is `libpython3.14.so.1.0`, whose suffix is `.0`, so it is
excluded. The 15 KB `libpython3.so` linker shim is included.

Consequences:

- The reported `core_unstripped_bytes` and `core_stripped_bytes` are launcher
  plus shim, not the runtime. Do not quote them as the interpreter size.
- The report's Pareto frontier uses the same undercounted value. Treat the
  frontier as invalid until the predicate is fixed.
- `_external_libraries()` also starts from the core list. Use
  `scripts/check-abi.sh` for the release ABI gate rather than treating the
  metrics inventory as complete.
- Installed and archive sizes are not affected by this bug.

Verified corrections from the remote audits:

| Profile | Interpreter + libpython, unstripped | Stripped | Scope |
| --- | ---: | ---: | --- |
| `size` | 25,910,656 | 4,949,952 | `bin/python3.14` plus `lib/libpython3.14.so.1.0` |
| `lean` (original) | 20,081,296 | 4,209,856 | Same scope; stripped values are the headless launcher and libpython |
| `static` | 25,785,776 | 4,857,280 | Static-libpython executable only |

The `libpython3.so` shim was 15,368 bytes for `size` and 15,304 bytes for
`lean`. `readelf -d` showed that `bin/python3.14` requires
`libpython3.14.so.1.0`, not the shim.

## Distribution sizes

`static-lean` on `linux-x86_64`, from the CI benchmark snapshot:

| Distribution | Installed bytes | Archive bytes | Smoke imports |
| --- | ---: | ---: | --- |
| `headed` | 78,112,743 | 12,450,960 | `ssl`, `sqlite3`, `ctypes`, `tkinter` |
| `headless` | 69,146,001 | 11,396,640 | `ssl`, `sqlite3`, `ctypes` |
| `micro` | 49,003,849 | 6,568,892 | `ssl`, `sqlite3`, `ctypes`, `json`, `asyncio` |
| `nano` | 17,244,968 | 3,722,400 | `ssl`, `sqlite3`, `ctypes`, `json`, `asyncio` |
| `runtime` | 49,003,968 | 6,563,328 | `ssl`, `sqlite3`, `ctypes`, `json`, `asyncio` |
| `runtime-nano` | 17,245,087 | 3,724,212 | `ssl`, `sqlite3`, `ctypes`, `json`, `asyncio` |
| `test` | 254,108,716 | 27,283,788 | `ssl`, `sqlite3`, `ctypes`, `test` |

`runtime-nano` is 119 bytes larger than `nano` because it keeps
`site-packages`. `nano` is the smallest stdlib-only variant;
`runtime-nano` is the smallest variant that can carry preinstalled packages.

The `lto` `test` archive is an outlier at 64.2 MiB in the CI snapshot. Every
other `test` archive is close to 26 MiB. Investigate that cell before using it
as a baseline.

## Image sizes

`static-lean` on `linux-x86_64`:

| Image | Distribution | Final bytes | MiB |
| --- | --- | ---: | ---: |
| Debian slim | `runtime` | 131,471,769 | 125.38 |
| Distroless | `runtime` | 75,338,025 | 71.85 |
| Scratch | `runtime` | 65,259,602 | 62.24 |
| Scratch | `runtime-nano` | 33,500,721 | 31.95 |

The scratch root filesystem contributes 16,255,634 bytes. The rest is the
installed Python tree.

## Comparison with other runtimes

The comparison is not feature-normalized. CPython and SnugPy figures are
installed trees and compressed archives. MicroPython and PocketPy figures are
single stripped executables. Monty is an installed binary and wheel.

| Runtime | Approach | Deployment size |
| --- | --- | --- |
| CPython 3.14.9 full `test` build | Reference implementation | 242.3 MiB installed / 26.0 MiB `tar.xz` |
| SnugPy `static-lean` `runtime-nano` | CPython 3.14.9, trimmed and optimized | 16.4 MiB installed / 3.5 MiB `tar.xz` |
| MicroPython 1.29.0 | Independent C implementation | 0.82 MiB stripped Unix binary |
| PocketPy 2.2.0 | Independent C11 implementation | 0.59 MiB stripped CLI |
| Monty 1.7.0 | Independent Rust implementation | 34.7 MiB installed binary / 16.3 MiB wheel |

MicroPython and PocketPy were built from tagged source on 2026-11-28. Monty
1.7.0 is the manylinux x86-64 wheel from PyPI. The SnugPy archive is larger
than those subset interpreters; that is the cost of full CPython
compatibility. Monty provides VM-level resource limits and a capability-based
sandbox that SnugPy does not provide.

## Workloads

`measure` records:

- `startup_s`: `python -S -c pass`
- `startup_normal`: `python -c pass`
- `startup_imports`: `python -c 'import asyncio, ssl, sqlite3'`
- Peak RSS for `python -c pass`
- `benchmarks/workloads/cpu_bound.py`
- `benchmarks/workloads/io_bound.py`

Each command uses `--runs` repetitions, 10 by default. `--skip-perf` records
size and dependency data only.

## Reproduce

```bash
./scripts/setup-conda.sh "$HOME/ml_lab/envs/snugpy"
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate "$HOME/ml_lab/envs/snugpy"

./scripts/check-deps.sh
./scripts/fetch.sh 3.14 --zerodep
./scripts/build.sh 3.14 static-lean linux-x86_64 --jobs "$(nproc)"
./scripts/test.sh 3.14 static-lean linux-x86_64 --full --network
./scripts/package.sh 3.14 static-lean linux-x86_64
./scripts/measure.sh 3.14 static-lean linux-x86_64 --runs 10
./scripts/check-abi.sh out/v3.14.9/linux-x86_64/static-lean
./scripts/report.sh
```

`static-lean` must build in a Debian 12 environment with the documented
system libraries. A host without `/usr/include/openssl/ssl.h` produces a
runtime without `_ssl` and `_hashlib`; that is an environment failure, not a
valid measurement.

For image measurements:

```bash
./scripts/image-size.sh 3.14 static-lean linux-x86_64 \
  debian:bookworm-slim runtime
IMAGE_DOCKERFILE=docker/runtime-scratch.Dockerfile \
  ./scripts/image-size.sh 3.14 static-lean linux-x86_64 \
  debian:bookworm-slim runtime-nano
```

## Reproducibility limits

- The source pin is immutable: CPython `v3.14.9`, commit
  `ead82c07db1f111d613926ed1b6667411d768125`, SHA-256
  `e02d9ac21cebda6e46435369744a92c65cc7cd8669697694122cf97ffacd1e53`.
- Archive bytes are deterministic for the same staging tree and compressor.
  A different compressor version can change the bytes.
- The conda lock is Linux x86-64 only. Native macOS and Windows builds use
  their platform toolchains.
- At the audited commit, a variant smoke failure aborted packaging before
  `package.json` was written. The local `main` working tree now records
  per-variant status and writes metadata with a `failures` list. The CLI
  returns 1 when a selected variant failed.
- Remote GPU results are compatibility checks on shared GPUs. They are not
  benchmark data.

See [Verification evidence](../reference/verification.md) for the remote
checks and their logs.
