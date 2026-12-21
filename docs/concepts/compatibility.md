# Compatibility

SnugPy keeps the CPython implementation. It does not reimplement the language
or the C-extension ABI.

## What stays compatible

| Surface | Behavior |
| --- | --- |
| Language semantics | CPython 3.14.9 |
| Standard library | CPython standard library, minus files removed by the distribution |
| C-extension ABI | CPython 3.14 ABI |
| `sys.implementation.name` | `cpython` |
| Wheel tags | `cp314` for CPython 3.14 |
| `python -m venv` | Available in `headless`, `headed`, and `test` |
| `python -m pip` | Available in `headless`, `headed`, and `test` |

A runtime distribution can remove `pip`, `venv`, headers, and build tools. That
does not change the interpreter ABI. It changes what the prefix can do.

## Two version axes

SnugPy has a product version and a runtime version:

- Product version: `snugpy 0.1.0`, the build and packaging toolchain.
- Runtime version: CPython `3.14.9`, the interpreter in the archive.

The runtime reports the real CPython version through `sys.version_info`,
`sys.version`, and `sys.implementation`. The product version belongs in the
CLI, artifact names, Docker tags, and package metadata. Do not replace
`sys.version_info` with the product version.

Artifact names keep both:

```text
snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz
```

## Platform support

| Target | Status | Scope |
| --- | --- | --- |
| `linux-x86_64` | Release-approved | `static-lean` full CPython regression and zerodep tests |
| `linux-arm64` | CI-verified | Native ARM64 build, smoke tests, ABI check, packaging |
| `macos-arm64` | CI-verified | Native Apple Silicon build and packaging |
| `macos-x86_64` | CI-verified | Native Intel build and packaging |
| `windows-x86_64` | CI-verified | MSVC `PCbuild` and `PC/layout`, `tar.xz` layout |

`CI-verified` means the native workflow built, smoke-tested, packaged, and
measured the target. It does not mean the artifact is approved for release.

macOS archives currently link Homebrew libraries by absolute path. Treat them
as runner-compatible CI artifacts until dependency bundling is added. Windows
artifacts are `tar.xz` layouts, not `.exe` installers.

## Distribution-level compatibility

Removing files does not change the ABI, but it can break packages that expect
those files:

- `static-lean` sets `--without-doc-strings`. Torch 2.11 imports fail on such
  a build because `torch.distributed.rpc` asserts that docstrings exist. The
  audited `lean` build had the same option and failed. A `lean` build with
  docstrings restored passed, and that configuration is now in the local
  `main` working tree. See [PyTorch on H100](../guides/torch-h100.md).
- `runtime-nano` removes precompiled bytecode. Packages still import, but the
  first import compiles source files.
- `runtime` and `runtime-nano` keep `site-packages`, so native packages
  installed at image-build time survive. Their native dependencies must also
  be present.

## Compared with smaller interpreters

| Runtime | Approach | Compatibility | Main tradeoff |
| --- | --- | --- | --- |
| CPython 3.14.9 full `test` build | Reference implementation | Full language, stdlib, and C-extension ABI | Largest footprint |
| SnugPy 0.1.0 | CPython 3.14.9, trimmed and optimized | Full language and C-extension ABI; variants remove files | Release target is Linux x86_64; runtime variants have no pip |
| MicroPython 1.29.0 | Independent C implementation | Python 3.4 syntax with selected later features; subset stdlib | Not full CPython; no CPython C-extension ABI |
| PocketPy 2.2.0 | Independent C11 implementation | Python 3 subset | Game-scripting focus; not full CPython |
| Monty 1.7.0 | Independent Rust implementation | Partial Python 3.14 subset with a sandbox API | No ambient filesystem or network; capabilities supplied by the host |

Choose SnugPy when a program needs full CPython compatibility and CPython
wheels or extensions. Choose MicroPython or PocketPy when a small language
subset is enough. Choose Monty when the host must control every capability and
the program can run inside its sandbox API.

## Limits

- SnugPy is not a security sandbox. Use a container or VM.
- `static-lean` is non-PIE.
- Archives do not bundle external C libraries.
- macOS archives reference Homebrew dylibs.
- Windows artifacts are not installers.
- `runtime` and `runtime-nano` do not contain pip or `ensurepip`.
- `runtime-nano` compiles modules on first import.
- `static-lean` removes docstrings; torch compatibility on that profile is
  unverified. The fixed `lean` torch result comes from an isolated rebuild.
