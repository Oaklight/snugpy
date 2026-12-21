# Verification evidence

This page separates release evidence from experimental evidence. A passing
check applies only to the named profile, target, artifact, and host.

## Release evidence

`configs/release-selection.toml` approves exactly one cell:

```text
version 3.14 / target linux-x86_64 / profile static-lean / status approved
```

The release workflow verifies that selection, builds in `debian:bookworm`,
runs `test --full --network`, packages, measures, runs `check-abi.sh`, and
requires `tests.json` to contain `eligible: true`. The benchmark run
`46067091932` at commit `9e6fc6b` recorded the full CPython regression and
`zerodep` gates as passed for that cell.

The other six Linux profiles and the four native targets are CI-built and
smoke-tested. They are not release-approved. The native workflow uses native
runners, not QEMU.

## Repository checks

The deep audit recorded on 2026-12-19:

- `python -m unittest discover -s tests -v`: 54 tests passed at the audited
  commit.
- `python -m compileall -q snugpy_build tests benchmarks`: passed.
- No local `out/` tree was available for a fresh ABI or image re-validation.
  The audit relied on the checked-in CI results for those claims.

A separate run during this documentation update used the current `main`
working tree:

- `python3 -m unittest discover -s tests -v`: 59 tests, `OK`, exit 0.

The tests assert the profile flags, including `--without-doc-strings` in
`static-lean` but not in the current `lean`, the release selection,
distribution excludes, deterministic archives, per-variant packaging
failures, and path-traversal rejection. The unit tests do not build CPython.

## Remote host `rbh101`

The remote audits ran on 2026-12-19 at repository commit `baaaf0c`, in isolated
worktrees and `/tmp` directories. They did not push, merge, rebuild the shared
tree, or install torch into `out/`.

### `size` profile

Environment: CPython 3.14.9, GCC 16.2.0, `-Os`, shared libpython, H100 NVL on
the assigned GPU.

Passed with exit code 0:

- Interpreter version, `ssl` with OpenSSL 3.6.5, default TLS context, and
  HTTPS to PyPI from a clean environment.
- SQLite in-memory query, `ctypes.pythonapi`, `ensurepip` (pip 26.2.2), and
  `python -m pip`.
- venv creation, imports in the venv, and `pip install six`.
- Native C extension compile and import; `ping(41)` returned 42 and the module
  suffix was `.cpython-314-x86_64-linux-gnu.so`.
- Extracted `headless` smoke imports.
- Real PyTorch 2.11.0+cu128 matmul, backward, and SGD in the base prefix,
  extracted `headless` prefix, and venv.

Failures and limits:

- `tests/smoke.py` exited 1 because `_tkinter` and `_dbm` were absent from the
  build environment. The other seven checks passed. `headless` intentionally
  excludes Tk.
- `headed` packaging smoke failed because `_tkinter` was not built. The
  configure log shows `X11/Xlib.h` missing.
- GPU timing was contention-affected. It is not a performance result.

### `static` profile

Environment: GCC 16.2.0, `-Os`, `--disable-shared`, static libpython.

Passed with exit code 0:

- `ssl`, `_ssl`, `_hashlib`, `ctypes`, SQLite, `ensurepip`, pip, and venv.
- Native C extension compile and import.
- PyTorch 2.11.0+cu128 forward, backward, and optimizer in both the base
  prefix and an isolated venv.
- `Py_ENABLE_SHARED=0`, `LDLIBRARY=libpython3.14.a`.

Package smoke: `headless`, `micro`, `nano`, `runtime`, `runtime-nano`, and
`test` passed; `headed` failed on `_tkinter`. The headless archive SHA-256
matched the main `dist` archive (`1e41986e…c941b`).

### `lean` profile

Environment at audited commit `baaaf0c`: Clang `-Oz`, shared libpython,
`--without-doc-strings`. The current local `main` no longer passes that option
for `lean`.

- Core runtime checks passed: SSL, ctypes, SQLite, ensurepip, pip/venv, and
  native C ABI.
- PyTorch failed at import in both the base prefix and venv because torch
  requires docstrings. `python -O` did not help.
- An isolated rebuild without `--without-doc-strings` passed the same torch
  checks in both contexts. The same change is now in the local `main` working
  tree.
- `headless` and `nano` package smokes passed for both the original and the
  fixed build.

### Host-wide failures

`_tkinter` and `_dbm` were missing for every profile on `rbh101`:

- `_tkinter`: `tk.h:99:13: fatal error: 'X11/Xlib.h' file not found`.
- `_dbm`: no ndbm-compatible header. `_gdbm` itself built and was present.

These are toolchain dependency gaps, not profile-specific packaging defects.
The conda toolchain has Tk but no X11 headers, and the gdbm package lacks the
ndbm compatibility header.

### Packaging metadata issue

At the audited commit, `package.py` wrote `package.json` only after every
selected variant succeeded. The `headed` smoke failure aborted the loop, so
successful variants lost their metadata. Isolated fixes recorded per-variant
status and continued.

The local `main` working tree now includes that fix (commit `ef3aae6`, merged
as `47cbfff`): a failed variant keeps its archive, `package.json` records a
`failures` list, and the CLI returns 1 only when a selected variant failed.
The commits were ahead of `origin/main` when this page was written.

## Remote logs

The logs are on `rbh101`, not in the Git repository:

```text
~/projects/snugpy-rbh101/repo/logs/snugpy-size-report.md
~/projects/snugpy-rbh101/repo/logs/snugpy-size-torch.log
~/projects/snugpy-rbh101/repo/logs/snugpy-static-torch.log
~/projects/snugpy-rbh101/repo/logs/snugpy-lean-report.md
~/projects/snugpy-rbh101/repo/logs/snugpy-lean-torch.log
~/projects/snugpy-rbh101/repo/logs/matrix-20261219-131506.log
```

The task description referred to `static-torch.log`; the actual filename is
`snugpy-static-torch.log`.

## Status vocabulary

- `已验证` / verified: the named command or check ran and passed in the stated
  scope.
- `失败` / failed: the named check ran and failed. The failure is recorded
  above rather than hidden.
- `未验证` / not verified: no check ran in that scope.
- `进行中` / ongoing: work has started but no verified result exists.
