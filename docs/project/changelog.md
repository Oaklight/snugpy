# Changelog

The authoritative changelog is the repository
[`CHANGELOG.md`](https://github.com/Oaklight/snugpy/blob/main/CHANGELOG.md).
It follows Keep a Changelog and Semantic Versioning.

## 0.1.0

- First public release of the SnugPy build and measurement toolchain.
- Seven build profiles: `baseline`, `size`, `lto`, `static`, `clang-oz`,
  `lean`, and `static-lean`.
- Seven distribution variants: `headless`, `headed`, `test`, `micro`, `nano`,
  `runtime`, and `runtime-nano`.
- Debian slim, distroless, and `scratch` runtime images.
- ABI verification, deterministic `tar.xz` packaging, external-library
  inventory, and size, startup, RSS, and workload measurements.
- GitHub Actions release workflow for PyPI, Docker Hub, and GitHub Releases.

## Known limitations

- CPython `3.14.9` on `linux-x86_64` is the only release-approved target.
- `static-lean` is non-PIE.
- Runtime variants do not include pip, `ensurepip`, headers, or build tools.
- Archives do not bundle external C libraries.
- `runtime-nano` compiles modules on first import.
- macOS archives reference Homebrew dylibs; Windows artifacts are `tar.xz`
  layouts, not installers.
