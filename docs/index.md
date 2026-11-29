# SnugPy

**Whole Python. Small footprint.**

SnugPy turns a pinned CPython source tree into a deployable runtime. It keeps
the Python language, the core standard library, and the CPython C-extension
ABI. It removes files that a runtime does not need: tests, development
archives, headers, IDLE, Tk, pip, and precompiled bytecode where the selected
variant allows it.

The smallest published runtime variant, `runtime-nano`, is 16.4 MiB installed
and 3.5 MiB compressed. The full CPython `test` build from the same
`static-lean` pipeline is 242.3 MiB installed and 26.0 MiB compressed.

!!! note "Current release"

    SnugPy 0.1.0 targets CPython 3.14.9. `linux-x86_64` is the only
    release-approved target. Native CI builds exist for `linux-arm64`,
    `macos-arm64`, `macos-x86_64`, and `windows-x86_64`, but those artifacts
    are not yet approved for release.

## At a glance

| Property | SnugPy 0.1.0 |
| --- | --- |
| Implementation | CPython 3.14.9 |
| Compatibility | Full CPython language and C-extension ABI |
| Smallest runtime | `runtime-nano`: 16.4 MiB installed, 3.5 MiB archive |
| Reduction from full CPython | 93.2% installed, 86.4% archive |
| Agent sandbox image | 31.95 MiB `scratch` image |
| Release target | `linux-x86_64` |
| Native build targets | `linux-arm64`, `macos-arm64`, `macos-x86_64`, `windows-x86_64` |

## Start here

| I want to... | Read |
| --- | --- |
| Install the CLI or a runtime | [Installation](getting-started/installation.md) |
| Run the first command | [Quick start](getting-started/quickstart.md) |
| Pick a runtime variant | [Choose a distribution](getting-started/distributions.md) |
| Understand how the build works | [Runtime model](concepts/runtime-model.md) |
| Check Python and platform support | [Version matrix](reference/version-matrix.md) |
| Use a Docker sandbox | [Docker and sandboxes](guides/docker.md) |
| Use conda | [Conda](guides/conda.md) |

## What SnugPy is

SnugPy is a build and packaging system around CPython, not a new Python
implementation. The interpreter still reports CPython `3.14.9`, loads CPython
extension modules, and uses the CPython standard library. The size reduction
comes from compiler settings and from removing files that are not needed at
runtime.

## What SnugPy is not

- It is not a security sandbox by itself. `static-lean` is a non-PIE
  executable. Use a container or VM as the security boundary.
- It is not a replacement for MicroPython, PocketPy, or Monty when a Python
  subset is enough. SnugPy keeps full CPython compatibility.
- It is not a package installer in the `runtime`, `runtime-nano`, `micro`, or
  `nano` variants. Those variants remove pip and `ensurepip`.
- It is not yet released beyond `linux-x86_64`.
