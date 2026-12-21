# Package artifacts

## What packaging does

`scripts/package.sh` copies the install prefix once, strips debug symbols from
ELF binaries and archives in the staging tree, and writes one deterministic
`tar.xz` archive per selected distribution. The original prefix under `out/`
keeps its symbols for debugging.

```bash
./scripts/package.sh 3.14 static-lean linux-x86_64
```

Without `--distribution`, the command packages all seven configured variants.
Select one distribution while iterating:

```bash
./scripts/package.sh 3.14 static-lean linux-x86_64 \
  --distribution runtime-nano
```

Repeat `--distribution` to select several variants. The CLI equivalent is:

```bash
python -m snugpy_build.cli package 3.14 static-lean linux-x86_64 \
  --distribution headless --distribution runtime-nano
```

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
staging tree produces the same archive bytes when the compressor version is
the same. The package metadata records the archive size and SHA-256 digest.
The remote `static` headless archive matched the main `dist` archive
(`1e41986e…c941b`), which is a cross-host check for that artifact.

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

## Known metadata failure mode

On the tested code, `package()` writes `package.json` only after the selected
variant loop finishes. `_smoke_extracted()` raises on a failed variant, so a
`headed` failure aborts the run and discards metadata for variants that already
passed. This happened on `rbh101`, where `_tkinter` was not built.

The remote audits tested isolated fixes that record per-variant status and
continue. Those fixes are not merged. Until they are, select passing variants
explicitly:

```bash
./scripts/package.sh 3.14 size linux-x86_64 \
  --distribution headless --distribution nano
```

The archives themselves are still valid when their own smoke passes. The
missing file is the aggregate metadata.

## Release workflow

`.github/workflows/release.yml` verifies the source version and the approved
release profile, builds and fully tests `static-lean`, publishes the Python
package to PyPI, pushes Docker Hub images, and creates the GitHub Release with
archives, checksums, and the report.

Release requires repository secrets for PyPI and Docker Hub. Do not publish a
release from a local build unless the same gates have passed.
