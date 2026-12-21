# Quick start

## Use the CLI

```bash
snugpy --version
snugpy list
snugpy paths 3.14 static-lean linux-x86_64
```

`snugpy list` prints the configured versions, targets, profiles, and
distributions. `snugpy paths` prints the source, work, build, prefix, results,
and archive paths for one build cell.

## Run a runtime archive

```bash
tar -xJf snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz
cd snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano
./bin/python3.14 -c 'import ssl, sqlite3, json; print("runtime-ok")'
```

`runtime-nano` removes `__pycache__`. The first import of a standard-library
module compiles it. Use `runtime` when startup latency matters more than image
size.

## Run the Docker image

```bash
docker run --rm --entrypoint python3.14 oaklight/snugpy:0.1.0 \
  -c 'import ssl, sqlite3; print("runtime-ok")'
```

The default image has no shell. Use `oaklight/snugpy:0.1.0-debian` when you
need a shell or apt during development.

## Create a virtual environment

Only the `headless`, `headed`, and `test` distributions keep `venv` and
`ensurepip`. Runtime variants do not. With a `headless` archive:

```bash
./bin/python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install six
```

See [pip and venv](../guides/pip-venv.md) for the full variant matrix and
native-extension requirements.

## Build one distribution

The source build requires the conda toolchain. See
[Build from source](../guides/build.md).

```bash
./scripts/setup-conda.sh "$HOME/ml_lab/envs/snugpy"
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate "$HOME/ml_lab/envs/snugpy"

./scripts/fetch.sh 3.14 --zerodep
./scripts/build.sh 3.14 static-lean linux-x86_64 --jobs "$(nproc)"
./scripts/test.sh 3.14 static-lean linux-x86_64 --smoke
./scripts/package.sh 3.14 static-lean linux-x86_64 --distribution runtime-nano
```

The archive is written under `dist/`. If you omit `--distribution`, the
packager builds all seven configured variants.
