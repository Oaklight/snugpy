# Runtime model

SnugPy is a pipeline around a pinned CPython source tree:

```text
pinned CPython source
        |
        v
build profile (compiler, configure flags, link environment)
        |
        v
installed prefix
        |
        v
distribution filter (remove files, keep a coherent runtime)
        |
        +--> tar.xz archive
        +--> Docker image
```

A profile and a distribution answer different questions. The profile decides
how the interpreter is compiled. The distribution decides which installed
files ship to users.

## Build profiles

| Profile | Compiler | Key configuration | Purpose |
| --- | --- | --- | --- |
| `baseline` | GCC | Shared libpython, upstream optimization | Reference build |
| `size` | GCC `-Os` | Shared libpython | Size-oriented code generation |
| `lto` | GCC `-Os` | `--with-lto`, shared libpython | Size plus link-time optimization |
| `static` | GCC `-Os` | `--disable-shared` | Static libpython linkage; not a fully static system binary |
| `clang-oz` | Clang `-Oz` | Shared libpython | Aggressive size experiment |
| `lean` | Clang `-Oz` | `--gc-sections` | Shared size experiment; docstrings restored in current `main` |
| `static-lean` | Clang `-Oz` | Static libpython, `--without-doc-strings`, non-PIE, safe ICF, Debian 12 libraries | Release deployment core |
| `macos-static` | Clang `-Os` | Static libpython, environment libraries | Native macOS CI builds |
| `windows-release` | MSVC | `PCbuild` Release, `PC/layout` | Native Windows CI builds |

`clang-oz`, `lean`, and `static-lean` are marked `experimental` in
`configs/profiles.toml`. That flag is metadata; release approval is a separate
decision in `configs/release-selection.toml`. Only `static-lean` on
`linux-x86_64` is approved.

`static-lean` is a non-PIE executable, so container or VM isolation must be the
security boundary. It links Debian 12 system libraries instead of conda-forge
libraries. `static` links libpython into the executable but still uses dynamic
system libraries.

`lean` no longer passes `--without-doc-strings`; `static-lean` still does.
The torch evidence for the fixed `lean` configuration comes from an isolated
rebuild. See [PyTorch on H100](../guides/torch-h100.md).

## Distribution filtering

Packaging starts from one stripped install tree. Each distribution applies an
exclude list from `configs/distributions.toml`, then creates a deterministic
`tar.xz` archive. The archive keeps one top-level directory and includes the
CPython PSF license and the third-party license inventory.

The filter is file-based. It does not rewrite the interpreter. This is why a
runtime variant keeps CPython semantics and the C-extension ABI even after
tests, headers, and pip are removed.

## Installed layout

A runtime archive contains a normal CPython prefix:

```text
bin/python3.14
lib/libpython3.14.so.1.0      # shared profiles only
lib/libpython3.so             # linker name, not the runtime library
lib/python3.14/
lib/python3.14/site-packages/ # runtime variants keep this
include/python3.14/           # headless/headed/test only
```

`bin/python3.14` is the interpreter. `sys.prefix` points at the extracted
directory. `sys.base_prefix` equals `sys.prefix` unless the interpreter runs
inside a virtual environment.

## Core size is not the launcher size

The `core` metric in `metrics.json` is a launcher-plus-shim measurement. It
misses `libpython3.14.so.1.0` because the file suffix is `.0`. Use installed
and archive sizes for comparisons. For the remote `size` build, the actual
interpreter plus libpython was 25,910,656 bytes unstripped and 4,949,952 bytes
stripped. The `libpython3.so` shim was 15,368 bytes and is not loaded by
`python3.14`.

See [Benchmarks](../guides/benchmarks.md) for the full scope and the
measurement bug.

## External libraries

Distribution archives do not bundle external C libraries. The interpreter core
needs `libc`, `libm`, and the dynamic loader. Optional extension modules load
libraries by soname:

- OpenSSL for `_ssl` and `_hashlib`
- SQLite for `_sqlite3`
- zlib, zstd, bz2, lzma, libffi, and libuuid

The runtime image must provide these libraries, or the archive must be used
with the matching system libraries. The exact inventory and ABI gate are in
[Runtime libraries](../reference/runtime-libraries.md).

## Build workspace

| Path | Contents |
| --- | --- |
| `sources/` | Verified upstream source trees; ignored |
| `work/` | Per-cell build trees; ignored |
| `out/` | Per-cell install prefixes; ignored |
| `dist/` | Distribution archives; ignored |
| `results/` | Metadata per cell; `summary.csv` and `report.md` are tracked |

Each profile has a separate work tree, install prefix, logs, and result
directory. A failed profile does not overwrite a working one.
