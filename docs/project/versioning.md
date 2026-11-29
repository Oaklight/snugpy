# Versioning

## Product version and runtime version

SnugPy keeps two version axes separate:

- Product version: the build, packaging, and CLI toolchain. It uses SemVer,
  starting at `0.1.0`.
- Runtime version: the CPython version in the archive. It uses the CPython
  version, currently `3.14.9`.

The runtime must report the real CPython version through `sys.version_info`,
`sys.version`, and `sys.implementation`. The product version belongs in the CLI,
artifact names, package metadata, and container tags.

## Artifact naming

```text
snugpy-<product>-cpython<python>-<target>-<profile>-<distribution>.tar.xz
```

Example:

```text
snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz
```

Docker tags follow the product release, with a suffix for the image type:

```text
oaklight/snugpy:0.1.0
oaklight/snugpy:0.1.0-runtime
oaklight/snugpy:0.1.0-distroless
oaklight/snugpy:0.1.0-debian
```

## Python version policy

The compatibility floor for the SnugPy tooling and for `zerodep` is Python 3.10.
That is not a distribution claim. CPython has a different ABI in each minor
release. The initial target is one pinned CPython 3.14 maintenance release.

Future versions are added as their own pinned source, build matrix, ABI check,
and release decision. Compiled objects, prefixes, and configuration are never
shared between minor versions.

## Conda package versions

If SnugPy publishes a conda runtime package, the package version should follow
the runtime version, for example `snugpy 3.14.9`. The product version can be
encoded in the build string. This makes `conda install snugpy=3.14` meaningful.
The PyPI CLI package stays on the product version.

A conda package that only installs the CLI should stay on the product version
and use `python -m pip` inside the environment. It must not claim to provide
the environment's `python` package.
