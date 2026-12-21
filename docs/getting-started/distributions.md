# Choose a distribution

SnugPy has two independent concepts:

- A **profile** controls compiler flags and CPython configure options.
- A **distribution** controls which files from the installed prefix are kept.

Every profile can produce every distribution. The release profile is
`static-lean`; the default distribution is `headless`.

## Distribution variants

| Distribution | Removes | Smoke imports | Intended use |
| --- | --- | --- | --- |
| `headless` (default) | Tests, test-only extensions, IDLE, Tk, static archives, `python.o` | `ssl`, `sqlite3`, `ctypes` | Servers and general containers |
| `headed` | Tests, test-only extensions, development archives and objects | `ssl`, `sqlite3`, `ctypes`, `tkinter` | Workstations that need Tk/IDLE |
| `test` | Nothing | `ssl`, `sqlite3`, `ctypes`, `test` | Full CPython comparison and compatibility testing |
| `micro` | Installer, docs, tests, headers, development files, Tk, curses, dbm, readline | `ssl`, `sqlite3`, `ctypes`, `json`, `asyncio` | Stdlib-only agent sandboxes |
| `nano` | `micro` plus `__pycache__` | `ssl`, `sqlite3`, `ctypes`, `json`, `asyncio` | Smallest stdlib-only image |
| `runtime` | `micro` layout without pip; keeps `site-packages` | `ssl`, `sqlite3`, `ctypes`, `json`, `asyncio` | Agent sandboxes with preinstalled packages |
| `runtime-nano` | `runtime` plus no `__pycache__` | `ssl`, `sqlite3`, `ctypes`, `json`, `asyncio` | Smallest agent sandbox with preinstalled packages |

`headless`, `headed`, and `test` keep `include/`, `config-*/Makefile`,
`ensurepip`, `venv`, and `site-packages`, so `pip install` and `venv` work.
`micro`, `nano`, `runtime`, and `runtime-nano` are runtime-only: no pip, no
venv, no headers, no build scripts, no `pydoc_data`, and no test or terminal-UI
extension modules.

`headless` and `headed` drop only the test-only extensions (`_test*`,
`_ctypes_test`, `xxlimited*`, `xxsubtype`, `_xxtestfuzz`) and keep curses and
readline. `runtime` keeps `site-packages`, so packages installed at image
build time survive; only pip, setuptools, `ensurepip`, and `bin/pip*` are
removed. `nano` and `runtime-nano` also drop precompiled bytecode, so each
process compiles modules on first import.

## Which one should I use?

Use `headless` when you need a general Python that can create virtual
environments and install packages. It is the default and the most flexible
non-test distribution.

Use `runtime` when you build an application image. It keeps `site-packages`,
so packages installed during the image build, such as numpy or pandas, survive.
It removes pip, `ensurepip`, headers, and build files.

Use `runtime-nano` when image size is the primary constraint. It also removes
precompiled bytecode. Every process compiles modules on first import, so expect
a startup cost, especially on a read-only filesystem.

Use `micro` or `nano` when the image does not need `site-packages`. They are
smaller than the runtime variants but cannot carry preinstalled third-party
packages.

Use `test` only for compatibility checks and size comparisons against full
CPython. It includes the CPython test suite and is much larger.

## Archive names

Variant names are appended to the archive filename:

```text
snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz
```

The name contains the product version, the CPython version, the target, the
profile, and the distribution. Keep all five when you publish or cache an
artifact.

## Packaging behavior

The packager copies and strips the prefix once, then derives the selected
variants from the same staging tree. When `--distribution` is omitted, it
builds all seven variants. Repeat the flag to select several:

```bash
./scripts/package.sh 3.14 static-lean linux-x86_64 \
  --distribution headless --distribution runtime-nano
```

Each archive is extracted and smoke-tested. The current local `main` working
tree records a failed variant in `package.json` and continues with the
remaining variants. The CLI returns 1 when a selected variant failed. See
[Package artifacts](../guides/package.md).
