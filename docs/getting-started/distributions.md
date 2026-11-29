# Choose a distribution

SnugPy has two independent concepts:

- A **profile** controls compiler flags and CPython configure options.
- A **distribution** controls which files from the installed prefix are kept.

Every profile can produce every distribution. The release profile is
`static-lean`; the default distribution is `headless`.

## Distribution variants

| Distribution | Removes | Keeps pip/venv | Intended use |
| --- | --- | --- | --- |
| `headless` | tests, test-only extensions, IDLE, Tk, static archives | yes | Servers and general containers |
| `headed` | tests, test-only extensions, development archives | yes | Workstations that need Tk/IDLE |
| `test` | nothing | yes | Full CPython comparison and compatibility testing |
| `micro` | installer, docs, tests, headers, Tk, curses, dbm, readline | no | Stdlib-only agent sandboxes |
| `nano` | `micro` plus `__pycache__` | no | Smallest stdlib-only image |
| `runtime` | `micro` minus installer; keeps `site-packages` | no | Agent sandboxes with preinstalled packages |
| `runtime-nano` | `runtime` plus no `__pycache__` | no | Smallest sandbox with preinstalled packages |

## Which one should I use?

Use `headless` when you need a general Python that can create virtual
environments and install packages. It is the default and the most flexible
non-test distribution.

Use `runtime` when you build an application image. It keeps `site-packages`, so
packages installed during the image build, such as numpy or pandas, survive.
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
