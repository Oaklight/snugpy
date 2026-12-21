# Version and distribution matrix

This page is the consolidated inventory of what SnugPy builds. It covers one
pinned CPython version and five native target definitions; only
`linux-x86_64` is release-approved. A new CPython minor version is a separate
build matrix, not a configuration switch.

Snapshot sources:

- Other profile metrics: CI run `45948508874` on `main`, commit `39329e3`.
- `static-lean` metrics, image sizes, and release gate: benchmark run
  `46067091932`, commit `9e6fc6b`.
- Native platform builds: workflow run `46144504007`, commit `b8e2d8f`.
- Checked-in `results/report.md`: generated 2026-11-28.

The checked-in results are a snapshot, not a live measurement. The remote
`rbh101` audits on 2026-12-19 provide additional, separately scoped evidence.

## Supported Python versions

| Python | Role | Status |
| --- | --- | --- |
| 3.10 | Minimum for the SnugPy tooling and pinned zerodep; planned distribution target | Planned |
| 3.11 | Planned distribution target | Planned |
| 3.12 | Toolchain interpreter today; planned distribution target | Planned |
| 3.13 | Planned distribution target | Planned |
| 3.14.9 | Pinned build target | Built, fully tested, release-eligible with `static-lean` |

The next distribution targets are CPython 3.13, 3.12, 3.11, and 3.10, in that
order. The 3.10 floor is a tooling requirement and does not imply that a 3.10
distribution already exists. Each built CPython minor version gets its own
pinned source archive, build prefix, extension ABI, test matrix, and release
decision.

## Platforms

| Platform | Runner | Status |
| --- | --- | --- |
| `linux-x86_64` | `ubuntu-24.04` | Built, fully tested, release-approved |
| `linux-arm64` | `ubuntu-24.04-arm` | CI-built and smoke-tested; release approval pending |
| `macos-arm64` | `macos-15` | CI-built and smoke-tested; release approval pending |
| `macos-x86_64` | `macos-15-intel` | CI-built and smoke-tested; release approval pending |
| `windows-x86_64` | `windows-2025` | CI-built and smoke-tested; release approval pending |

Linux `static-lean` is built inside `debian:bookworm`; Linux ARM64 uses the
same container on an ARM64 runner. macOS uses native Clang and Homebrew
dependencies; its archives still reference Homebrew dylibs by absolute path.
Windows uses CPython `PCbuild` and `PC/layout` with MSVC and ships a `tar.xz`
layout rather than an installer. Docker is used only for Linux.

## Build profiles

Installed and archive bytes use the default `headless` distribution. Startup
is the median warm-cache `python -c pass` time. RSS is the peak for the same
command.

| Profile | Headless installed | Headless archive | Startup | RSS |
| --- | ---: | ---: | ---: | ---: |
| `baseline` | 71,938,414 | 12,364,144 | 9.273 ms | 10,280 KiB |
| `size` | 69,929,173 | 11,752,804 | 9.609 ms | 9,060 KiB |
| `lto` | 69,716,861 | 11,721,212 | 10.716 ms | 8,872 KiB |
| `static` | 69,850,724 | 11,743,108 | 9.944 ms | 8,860 KiB |
| `clang-oz` | 69,796,546 | 11,757,624 | 10.398 ms | 8,736 KiB |
| `lean` | 68,408,095 | 11,453,428 | 10.325 ms | 8,344 KiB |
| `static-lean` | 69,146,001 | 11,396,640 | 13.873 ms | 7,516 KiB |

`static-lean` is the only release-eligible profile. Benchmark run
`46067091932` passed the full CPython regression suite and the `zerodep` tests
with network access (`eligible: true`, no failures or skips). The other six
profiles still run smoke tests only and remain experimental.

Startup medians vary by several milliseconds between CI runs. Treat them as
order-of-magnitude indicators, not a stable ranking. Installed and archive
sizes are stable across runs.

### Core metric caveat

The CI snapshot's `core` column is not shown here because it undercounts the
runtime. `metrics.py` matches `libpython*.so` but not
`libpython3.14.so.1.0`, and it includes the small `libpython3.so` linker
shim. The resulting `core_stripped_bytes` is launcher plus shim. The report's
Pareto frontier uses the same value.

Verified remote corrections:

| Profile | Interpreter + libpython, unstripped | Stripped | Scope |
| --- | ---: | ---: | --- |
| `size` | 25,910,656 | 4,949,952 | Launcher plus `libpython3.14.so.1.0` |
| `lean` (original) | 20,081,296 | 4,209,856 | Same scope; stripped values from the headless tree |
| `static` | 25,785,776 | 4,857,280 | Static-libpython executable |

Do not compare these remote values directly with the CI table; they come from
a different host and commit.

## Distribution variants

Cells show installed size / archive size in MiB. Every profile produces all
seven variants from the same stripped installation tree.

| Profile | `headed` | `headless` | `micro` | `nano` | `runtime` | `runtime-nano` | `test` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline` | 77.2 / 12.8 | 68.6 / 11.8 | 49.5 / 7.2 | 20.6 / 4.5 | 49.5 / 7.2 | 20.6 / 4.5 | 237.3 / 27.0 |
| `size` | 75.3 / 12.2 | 66.7 / 11.2 | 47.6 / 6.6 | 18.7 / 3.9 | 47.6 / 6.6 | 18.7 / 3.9 | 233.3 / 26.2 |
| `lto` | 75.1 / 12.2 | 66.5 / 11.2 | 47.4 / 6.6 | 18.5 / 3.9 | 47.4 / 6.6 | 18.5 / 3.9 | 286.3 / 64.2 |
| `static` | 75.2 / 12.2 | 66.6 / 11.2 | 47.5 / 6.6 | 18.6 / 3.9 | 47.5 / 6.6 | 18.6 / 3.9 | 241.0 / 26.2 |
| `clang-oz` | 75.1 / 12.2 | 66.6 / 11.2 | 47.4 / 6.6 | 18.6 / 3.9 | 47.4 / 6.6 | 18.6 / 3.9 | 233.1 / 26.3 |
| `lean` | 73.8 / 11.9 | 65.2 / 10.9 | 46.2 / 6.3 | 17.3 / 3.6 | 46.2 / 6.3 | 17.3 / 3.6 | 232.8 / 26.0 |
| `static-lean` | 74.5 / 11.9 | 65.9 / 10.9 | 46.7 / 6.3 | 16.4 / 3.5 | 46.7 / 6.3 | 16.4 / 3.6 | 242.3 / 26.0 |

The `lto` `test` archive at 64.2 MiB is an outlier. Every other `test` archive
is close to 26 MiB. Investigate before using that cell as a baseline.

## `static-lean` distribution detail

| Distribution | Installed bytes | Archive bytes | Smoke imports |
| --- | ---: | ---: | --- |
| `headed` | 78,112,743 | 12,450,960 | `ssl`, `sqlite3`, `ctypes`, `tkinter` |
| `headless` | 69,146,001 | 11,396,640 | `ssl`, `sqlite3`, `ctypes` |
| `micro` | 49,003,849 | 6,568,892 | `ssl`, `sqlite3`, `ctypes`, `json`, `asyncio` |
| `nano` | 17,244,968 | 3,722,400 | `ssl`, `sqlite3`, `ctypes`, `json`, `asyncio` |
| `runtime` | 49,003,968 | 6,563,328 | `ssl`, `sqlite3`, `ctypes`, `json`, `asyncio` |
| `runtime-nano` | 17,245,087 | 3,724,212 | `ssl`, `sqlite3`, `ctypes`, `json`, `asyncio` |
| `test` | 254,108,716 | 27,283,788 | `ssl`, `sqlite3`, `ctypes`, `test` |

`runtime` is the agent-sandbox target. It keeps `site-packages` so
`numpy`/`pandas` installed at image-build time survive, and removes `pip`,
`ensurepip`, headers, and build files.

`runtime-nano` is the compact agent-sandbox target. It keeps `site-packages`,
but removes `__pycache__` from both the standard library and installed
packages. Imports compile on first use. Its installed tree is 31,758,881 bytes
smaller than `runtime`. `nano` remains the smallest stdlib-only variant; its
installed tree is 119 bytes smaller than `runtime-nano`.

## Runtime image footprint

Measurements use `static-lean` on `linux-x86_64`.

| Image | Distribution | Final bytes | MiB | Shell | Package manager |
| --- | --- | ---: | ---: | --- | --- |
| Debian slim | `runtime` | 131,471,769 | 125.38 | yes | apt |
| Distroless | `runtime` | 75,338,025 | 71.85 | no | no |
| Scratch | `runtime` | 65,259,602 | 62.24 | no | no |
| Scratch | `runtime-nano` | 33,500,721 | 31.95 | no | no |

The scratch root filesystem contributes 16,255,634 bytes. It contains only
`libc`, `libm`, `libmvec`, `libgcc_s`, `libstdc++`, the documented optional
libraries, NSS files, CA certificates, tzdata, and minimal runtime
directories. It runs as UID 65532.

## External libraries used by `static-lean`

The interpreter core needs only `libc`, `libm`, and the dynamic loader.
Optional extensions load these libraries by soname:

| SONAME | Bytes | Debian package | Loaded by |
| --- | ---: | --- | --- |
| `libcrypto.so.3` | 4,742,424 | `libssl3` | `_ssl`, `_hashlib` |
| `libsqlite3.so.0` | 1,437,848 | `libsqlite3-0` | `_sqlite3` |
| `libzstd.so.1` | 763,816 | `libzstd1` | `_zstd` |
| `libssl.so.3` | 688,160 | `libssl3` | `_ssl` |
| `liblzma.so.5` | 190,456 | `liblzma5` | `_lzma` |
| `libz.so.1` | 121,280 | `zlib1g` | `zlib`, `binascii` |
| `libbz2.so.1.0` | 74,688 | `libbz2-1.0` | `_bz2` |
| `libffi.so.8` | 43,480 | `libffi8` | `_ctypes` |
| `libuuid.so.1` | 34,872 | `libuuid1` | `_uuid` |

The optional libraries total 8,097,024 bytes. `libcrypto` is 59% of that total.
See [Runtime libraries](runtime-libraries.md) for the ABI gate and image
strategy.

## Reproduce

See [Benchmarks and reproducibility](../guides/benchmarks.md) for the full
command sequence, including the Debian 12 requirement for `static-lean` and
the image measurement commands.
