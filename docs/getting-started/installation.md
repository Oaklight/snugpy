# Installation

There are two different things to install:

- The `snugpy` CLI, which builds and measures CPython distributions.
- The SnugPy runtime, which is a CPython distribution archive or Docker image.

The PyPI package named `snugpy` is the CLI. It is not the interpreter runtime.

## Install the CLI

### One-line installer

The installer requires Python 3.10 or newer. It creates an isolated virtual
environment under `${XDG_DATA_HOME:-$HOME/.local/share}/snugpy` and links the
CLI at `${XDG_BIN_HOME:-$HOME/.local/bin}/snugpy`.

```bash
curl -fsSL https://raw.githubusercontent.com/Oaklight/snugpy/main/install.sh | bash
snugpy --version
```

Pin a PyPI version:

```bash
curl -fsSL https://raw.githubusercontent.com/Oaklight/snugpy/main/install.sh |
  SNUGPY_VERSION=0.1.0 bash
```

Choose another prefix or executable directory:

```bash
curl -fsSL https://raw.githubusercontent.com/Oaklight/snugpy/main/install.sh |
  SNUGPY_PREFIX="$HOME/.local/share/snugpy" \
  SNUGPY_BIN_DIR="$HOME/.local/bin" bash
```

The installer refuses to reuse an unmarked non-empty directory. It also refuses
to replace an unrelated `snugpy` executable. Set `SNUGPY_FORCE=1` for the
executable conflict. Set `SNUGPY_PYTHON` to choose the Python used to create
the venv. Rerun the same command to update the managed venv.

The installed CLI reads configuration bundled in the wheel and writes build
outputs under the current directory. Running from a clone uses that clone's
`configs/` instead.

### pip

```bash
python -m pip install snugpy
```

### conda

There is no conda runtime package in 0.1.0. To put the CLI inside an active
conda environment, use pip from that environment:

```bash
conda activate myenv
python -m pip install snugpy
```

The one-line installer detects `CONDA_PREFIX`, reports it, and leaves the conda
environment unchanged. See [Conda](../guides/conda.md) for the runtime package
design and current limitations.

## Install a runtime

Runtime archives are attached to GitHub Releases. The archive contains one
top-level `snugpy-*` directory.

```bash
mkdir -p "$HOME/.local/opt"
tar -xJf snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz \
  -C "$HOME/.local/opt"
"$HOME/.local/opt/snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano/bin/python3.14" \
  -c 'import ssl, sqlite3; print("runtime-ok")'
```

Runtime variants do not contain pip, `ensurepip`, headers, or build tools.
Install Python packages during image or archive construction, or use the
`headless` distribution when you need pip and `venv`.

## Docker

The published images are `linux/amd64` only.

| Tag | Distribution | Base | Shell | pip |
| --- | --- | --- | --- | --- |
| `0.1.0`, `latest` | `runtime-nano` | `scratch` | no | no |
| `0.1.0-runtime` | `runtime` | `scratch` | no | no |
| `0.1.0-distroless` | `runtime` | distroless `cc-debian12` | no | no |
| `0.1.0-debian` | `runtime` | Debian 12 slim | yes | no |

```bash
docker run --rm --entrypoint python3.14 oaklight/snugpy:0.1.0 \
  -c 'import ssl, sqlite3; print("runtime-ok")'

docker run --rm --entrypoint python3.14 oaklight/snugpy:0.1.0-debian \
  -c 'import ssl, sqlite3; print("runtime-ok")'
```

## Verify the installation

```bash
snugpy --version
snugpy list
snugpy paths 3.14 static-lean linux-x86_64
```

For a runtime archive:

```bash
./bin/python3.14 -VV
./bin/python3.14 -c 'import sys; print(sys.prefix)'
```

## Uninstall

```bash
curl -fsSL https://raw.githubusercontent.com/Oaklight/snugpy/main/uninstall.sh | bash
```

For a custom prefix or executable directory, pass the same values to both the
installer and the uninstaller:

```bash
curl -fsSL https://raw.githubusercontent.com/Oaklight/snugpy/main/uninstall.sh |
  SNUGPY_PREFIX="$HOME/.local/share/snugpy" \
  SNUGPY_BIN_DIR="$HOME/.local/bin" bash
```

The uninstaller removes only a virtual environment with a valid
`.snugpy-install` marker and a symlink that points to that virtual
environment. It does not remove an unmarked directory. A pip installation in
a conda environment is removed with `python -m pip uninstall snugpy`.
