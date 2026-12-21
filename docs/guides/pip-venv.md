# pip and venv

The distribution variant decides whether pip and venv exist. The interpreter
ABI does not change.

## Availability

| Distribution | `python -m pip` | `python -m venv` | Headers / `python3.14-config` | Typical use |
| --- | --- | --- | --- | --- |
| `headless` | yes | yes | yes | General runtime and build host |
| `headed` | yes | yes | yes | Desktop/Tk runtime |
| `test` | yes | yes | yes | Full compatibility testing |
| `micro` | no | no | no | Stdlib-only sandbox |
| `nano` | no | no | no | Smallest stdlib-only sandbox |
| `runtime` | no | no | no | Sandbox with preinstalled packages |
| `runtime-nano` | no | no | no | Smallest sandbox with preinstalled packages |

`headless`, `headed`, and `test` keep `ensurepip`, `site-packages`, `venv`,
headers, and the `config-*` directory. `runtime` keeps `site-packages` but
removes pip, setuptools, `ensurepip`, `venv`, headers, and build files.
`runtime-nano` additionally removes `__pycache__`.

## Create a venv with `headless`

```bash
tar -xJf snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-headless.tar.xz
cd snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-headless
./bin/python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install six
python -c 'import ssl, sqlite3, ctypes; print("venv-ok")'
```

`python -m venv` uses the interpreter's bundled pip through `ensurepip`. The
venv has its own `site-packages` and does not modify the extracted prefix.

The remote `size` and `static` checks created venvs, imported `ssl`, `sqlite3`,
and `ctypes`, and installed packages from a local wheelhouse. The `size`
headless archive also passed a venv check after extraction. See
[Verification evidence](../reference/verification.md).

## Install packages into a runtime image

`runtime` and `runtime-nano` have no installer. Install packages during image
construction with a builder that has pip, then copy the resulting
`site-packages` into the runtime image. The packages must target CPython 3.14
and the `cp314` ABI, and their native dependencies must exist in the runtime
image.

```dockerfile
FROM python:3.14-slim AS builder
RUN pip install --target /packages numpy pandas

FROM oaklight/snugpy:0.1.0-runtime
COPY --from=builder /packages/ /opt/snugpy/lib/python3.14/site-packages/
COPY app/ /app/
USER 65532
ENTRYPOINT ["python3.14", "/app/main.py"]
```

The SnugPy project verified numpy 2.5.5 and pandas 3.1.1 inside the scratch
image in a separate local check. That check is not a CI gate, and the images
do not include those packages.

## Native extensions

An extension must match the CPython 3.14 ABI. Build it with the target
interpreter's headers, or install a `cp314` wheel. The `headless`, `headed`,
and `test` distributions include the headers and `python3.14-config` needed
for source builds. The runtime variants do not.

The external C libraries used by an extension must also be present. SnugPy
archives do not bundle them. See
[Runtime libraries](../reference/runtime-libraries.md).

## TLS note for venvs

A venv inherits the base interpreter's OpenSSL paths. On a host that lacks the
build environment's CA path, set `SSL_CERT_FILE` before running Python:

```bash
export SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
```

The scratch image already sets this variable.

## Torch

PyTorch is not part of any distribution. The H100 experiments installed the
`torch-2.11.0+cu128` cp314 wheel into `headless`-style prefixes and venvs.
The results, including the `lean` docstring failure and the fix now in the
local `main` working tree, are on [PyTorch on H100](torch-h100.md).
