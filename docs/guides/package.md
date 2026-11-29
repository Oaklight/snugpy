# Package artifacts

## What packaging does

`scripts/package.sh` copies the install prefix once, strips debug symbols from
ELF binaries and archives in the staging tree, and writes one deterministic
`tar.xz` archive per distribution. The original prefix under `out/` keeps its
symbols for debugging.

```bash
./scripts/package.sh 3.14 static-lean linux-x86_64
```

Select one distribution while iterating:

```bash
./scripts/package.sh 3.14 static-lean linux-x86_64 \
  --distribution runtime-nano
```

Repeat `--distribution` to select several variants.

## Archive naming

```text
snugpy-<product>-cpython<python>-<target>-<profile>-<distribution>.tar.xz
```

Example:

```text
snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz
```

The archive contains one top-level directory and the license files. Packaging
verifies that both the CPython PSF license and the third-party inventory are
present.

## Determinism

The archive stores normalized ownership, permissions, and timestamps. The same
staging tree produces the same archive bytes when the compressor version is the
same. The package metadata records the archive size and SHA-256 digest.

## Verify an archive

```bash
tar -tJf dist/snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz | head
mkdir -p /tmp/snugpy-check
tar -xJf dist/snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz \
  -C /tmp/snugpy-check
/tmp/snugpy-check/snugpy-*/bin/python3.14 -c 'import ssl, sqlite3; print("runtime-ok")'
```

Run `scripts/check-abi.sh` against the install prefix before publishing a new
target:

```bash
./scripts/check-abi.sh out/v3.14.9/linux-x86_64/static-lean
```

## Release workflow

`.github/workflows/release.yml` verifies the source version and the approved
release profile, builds and fully tests `static-lean`, publishes the Python
package to PyPI, pushes Docker Hub images, and creates the GitHub Release with
archives, checksums, and the report.

Release requires repository secrets for PyPI and Docker Hub. Do not publish a
release from a local build unless the same gates have passed.
