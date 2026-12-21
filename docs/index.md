# SnugPy

**Whole Python. Small footprint.**

SnugPy builds deployable runtimes from a pinned CPython 3.14.9 source tree. It
keeps the Python language, the core standard library, and the CPython
C-extension ABI. It removes files a runtime does not need: tests, development
archives, headers, IDLE, Tk, pip, and, in the nano variants, precompiled
bytecode.

!!! note "Current release"

    SnugPy 0.1.0 targets CPython 3.14.9. `static-lean` on `linux-x86_64` is
    the only release-approved cell. Native CI builds exist for `linux-arm64`,
    `macos-arm64`, `macos-x86_64`, and `windows-x86_64`, but those artifacts
    are not approved for release.

## At a glance

| Property | Verified value |
| --- | --- |
| Product / runtime | `snugpy 0.1.0` / CPython `3.14.9` |
| Compatibility | Full CPython language and C-extension ABI |
| Agent runtime with `site-packages` | `runtime-nano`: 17,245,087 installed bytes, 3,724,212 archive bytes |
| Smallest stdlib-only variant | `nano`: 17,244,968 installed bytes, 3,722,400 archive bytes |
| Full CPython `test` build | 254,108,716 installed bytes, 27,283,788 archive bytes |
| Scratch agent image | 33,500,721 bytes (31.95 MiB), `runtime-nano` |
| Release target | `linux-x86_64`, `static-lean` |
| Native CI targets | `linux-arm64`, `macos-arm64`, `macos-x86_64`, `windows-x86_64` |

The size values come from the checked-in CI snapshot for `static-lean`. They
are not live measurements. See [Benchmarks](guides/benchmarks.md) for scope
and reproduction commands.

## Start here

| I want to... | Read |
| --- | --- |
| Install the CLI or a runtime | [Installation](getting-started/installation.md) |
| Run the first command | [Quick start](getting-started/quickstart.md) |
| Pick a runtime variant | [Choose a distribution](getting-started/distributions.md) |
| Understand the build pipeline | [Architecture](concepts/architecture.md) |
| Use pip or venv | [pip and venv](guides/pip-venv.md) |
| Check sandbox limits | [Security and sandbox limits](concepts/security.md) |
| Review PyTorch H100 evidence | [PyTorch on H100](guides/torch-h100.md) |
| Check the JIT status | [JIT experiment](guides/jit.md) |
| Reproduce measurements | [Benchmarks](guides/benchmarks.md) |
| Look up a command | [CLI and Make targets](reference/cli.md) |

## What SnugPy is

SnugPy is a build, validation, packaging, and measurement system around
CPython. The interpreter still reports CPython 3.14.9, loads CPython extension
modules, and uses the CPython standard library. The size reduction comes from
compiler settings and from removing files that are not needed at runtime.

## What SnugPy is not

- It is not a security sandbox. `static-lean` is a non-PIE executable. Use a
  container or VM as the security boundary.
- It is not a replacement for MicroPython, PocketPy, or Monty when a Python
  subset is enough. SnugPy keeps full CPython compatibility.
- It is not a package installer in `runtime`, `runtime-nano`, `micro`, or
  `nano`. Those variants remove pip and `ensurepip`.
- It is not yet released beyond `linux-x86_64`.

## Evidence status

- Release: `static-lean` passed the full CPython 3.14.9 regression and
  `zerodep` gates in the recorded benchmark run.
- Experimental: real PyTorch 2.11.0+cu128 ran on H100 with the `size` and
  `static` profiles on `rbh101`. The audited `lean` build failed torch import
  because it removed docstrings; an isolated rebuild with docstrings passed.
  The `lean` fix is now in the local `main` working tree. `static-lean` still
  removes docstrings and its torch support is untested.
- Ongoing: the CPython experimental JIT is not enabled in any SnugPy profile.

See [Verification evidence](reference/verification.md) for the exact scope and
logs.
