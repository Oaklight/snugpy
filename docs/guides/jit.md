# CPython JIT experiment (ongoing)

Status: ongoing. No SnugPy profile enables CPython's experimental JIT, and no
SnugPy JIT result has been verified. Do not infer JIT support from the CPython
version alone.

## Current state

CPython 3.14 provides an upstream experimental JIT behind the
`--enable-experimental-jit` configure option. SnugPy's nine profiles do not
pass that option. The `configure` logs on the remote build host contain the
`checking for --enable-experimental-jit` probe, but the generated static-lean
configuration has empty `JIT_STENCILS_H` and `REGEN_JIT_COMMAND` values. No
SnugPy build has been tested with the JIT enabled.

This is separate from the `lean` docstring issue. Enabling JIT would be a new
build configuration and would need its own validation.

## What a valid experiment must record

1. A dedicated opt-in profile in `configs/profiles.toml`, with the exact
   configure option and compiler flags.
2. Build logs proving the JIT was enabled, not just that `configure` probed it.
3. Smoke, ABI, `zerodep`, and full CPython regression results for that profile.
4. Distribution smoke results. The JIT may change the files and libraries a
   runtime needs.
5. Size, startup, and workload measurements against the same profile without
   JIT, on the same host and toolchain.
6. Any failures, including architecture-specific failures. `linux-x86_64` is
   the only release target; a JIT result on another target would not transfer.

No such profile or result set exists in the repository at the time of writing.
Until it does, treat JIT as an open experiment with no size or performance
claims.

## Related evidence

- [Benchmarks and reproducibility](benchmarks.md) describes the measured
  non-JIT profiles.
- [PyTorch on H100](torch-h100.md) describes a different experiment and its
  caveats.
