# Docker and sandboxes

SnugPy runtime images are published at
[`oaklight/snugpy`](https://hub.docker.com/r/oaklight/snugpy). They are
`linux/amd64` only.

## Tags

| Tag | Distribution | Base | Shell | pip |
| --- | --- | --- | --- | --- |
| `0.1.0`, `latest` | `runtime-nano` | `scratch` | no | no |
| `0.1.0-runtime` | `runtime` | `scratch` | no | no |
| `0.1.0-distroless` | `runtime` | distroless `cc-debian12` | no | no |
| `0.1.0-debian` | `runtime` | Debian 12 slim | yes | no |

`runtime` keeps preinstalled `site-packages` and precompiled bytecode.
`runtime-nano` removes precompiled bytecode, so it starts smaller but compiles
modules on first import. The scratch and distroless images run as UID 65532
and contain no shell or package manager.

## Run

```bash
docker run --rm --entrypoint python3.14 oaklight/snugpy:0.1.0 \
  -c 'import ssl, sqlite3; print("runtime-ok")'

docker run --rm --entrypoint python3.14 oaklight/snugpy:0.1.0-debian \
  -c 'import ssl, sqlite3; print("runtime-ok")'
```

## Image footprint

| Image | Distribution | Final bytes | MiB | Shell | Package manager |
| --- | --- | ---: | ---: | --- | --- |
| Debian slim | `runtime` | 131,471,769 | 125.38 | yes | apt |
| Distroless | `runtime` | 75,338,025 | 71.85 | no | no |
| Scratch | `runtime` | 65,259,602 | 62.24 | no | no |
| Scratch | `runtime-nano` | 33,500,721 | 31.95 | no | no |

The scratch root filesystem is 16,255,634 bytes. It contains only the required
libraries, loader, CA certificates, tzdata, NSS files, and runtime directories.
The installed Python tree determines the rest of the image size.

## Build locally

```bash
./scripts/publish-images.sh 3.14 static-lean linux-x86_64 \
  --namespace oaklight --tag 0.1.0
```

Add `--push --latest` to publish. The script builds every image, runs the module
and SQLite smoke test, and pushes only after the test passes. The release
workflow supplies Docker Hub credentials through repository secrets.

## Agent sandbox pattern

For an agent sandbox, build a derived image from a runtime variant and install
third-party packages during the image build. The runtime variants remove pip,
so do not expect `pip install` at container runtime.

```dockerfile
FROM oaklight/snugpy:0.1.0-runtime
COPY app/ /app/
USER 65532
ENTRYPOINT ["python3.14", "/app/main.py"]
```

If the application needs packages such as numpy or pandas, install them in a
builder stage that uses a full CPython, then copy the resulting
`site-packages` into the `runtime` image. Verify the wheel ABI against CPython
3.14 before publishing.

## Security boundary

The images reduce installed contents; they do not define a sandbox. The
Dockerfiles do not configure seccomp, AppArmor, capabilities, read-only roots,
or resource limits. Set those controls when you run the container. The
`static-lean` interpreter is non-PIE.

See [Security and sandbox limits](../concepts/security.md) for the full
boundary and a deployment checklist.

## Limits

- The release workflow publishes `linux/amd64` images only. It does not publish
  multi-architecture manifests.
- The scratch image has no shell, package manager, or userland utilities.
- The archive and image do not bundle external C libraries. The scratch image
  contains a fixed set of sonames and CA files.
- `runtime-nano` compiles modules on first import.
- `static-lean` is non-PIE. The container or VM is the security boundary.
