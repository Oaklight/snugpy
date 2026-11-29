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

A profile and a distribution answer different questions. The profile decides how
the interpreter is compiled. The distribution decides which installed files
ship to users.

## Build profiles

| Profile | Compiler | Key configuration | Purpose |
| --- | --- | --- | --- |
| `baseline` | GCC | shared libpython | Reference build |
| `size` | GCC `-Os` | shared libpython | Size-oriented code generation |
| `lto` | GCC `-Os` | `--with-lto` | Size plus link-time optimization |
| `static` | GCC `-Os` | `--disable-shared` | Static libpython linkage |
| `clang-oz` | Clang `-Oz` | shared libpython | Aggressive size experiment |
| `lean` | Clang `-Oz` | no C docstrings, section GC | Smallest shared experiment |
| `static-lean` | Clang `-Oz` | no shared libpython, non-PIE, safe ICF, Debian 12 libraries | Release deployment core |

`static-lean` is the release profile for 0.1.0. It is a non-PIE executable, so
container or VM isolation must be the security boundary. It links Debian 12
system libraries instead of conda-forge libraries.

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
lib/python3.14/
lib/python3.14/site-packages/ # runtime variants keep this
include/python3.14/           # headless/headed/test only
```

`bin/python3.14` is the interpreter. `sys.prefix` points at the extracted
directory. `sys.base_prefix` equals `sys.prefix` unless the interpreter runs
inside a virtual environment.

## External libraries

Distribution archives do not bundle external C libraries. The interpreter core
needs `libc`, `libm`, and the dynamic loader. Optional extension modules load
libraries by soname:

- OpenSSL for `_ssl` and `_hashlib`
- SQLite for `_sqlite3`
- zlib, zstd, bz2, lzma, libffi, and libuuid

The runtime image must provide these libraries, or the archive must be used with
the matching system libraries. The exact inventory and ABI gate are in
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
