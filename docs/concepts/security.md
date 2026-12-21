# Security and sandbox limits

SnugPy is a runtime distribution, not a security boundary. It does not add
system-call filtering, resource governance, or an application sandbox. Run
untrusted code inside a container, VM, or another isolation layer that you
manage.

## What the images provide

| Image | Shell | Package manager | User | Notes |
| --- | --- | --- | --- | --- |
| Debian slim | yes | apt | root by default | General-purpose base; largest image |
| Distroless | no | no | `nonroot`, UID 65532 | glibc and CA certificates, minimal userland |
| Scratch | no | no | UID 65532 | Fixed library set, no shell or utilities |

The scratch image contains only the dynamic loader, the documented runtime
libraries, NSS files, CA certificates, tzdata, `/etc/passwd`, `/etc/group`,
`/tmp`, and `/home/nonroot`. Its `ENTRYPOINT` is `python3.14`. It has no shell
to exec and no package manager to install tools at runtime.

These properties reduce image contents. They are not a sandbox policy. The
Dockerfiles do not configure seccomp, AppArmor, SELinux, capabilities,
read-only filesystems, or CPU/memory limits. Apply those controls at
`docker run`, in your orchestrator, or in the VM configuration.

## `static-lean` is non-PIE

The release profile links the interpreter with `-no-pie`. This reduces dynamic
relocations and size, but the main executable does not use PIE-based address
randomization. Use it only where the container or VM is the security boundary.

Other hardening choices in `static-lean` are build-time tradeoffs, not
security features: `--gc-sections`, safe ICF, hidden visibility, and no unwind
tables. Safe ICF is used because aggressive ICF merged address-taken type-slot
functions and caused CPython regression failures.

## Filesystem and network behavior

CPython can read and write the filesystem, open sockets, spawn processes, and
load native extensions. SnugPy does not restrict those operations. The
`runtime` variants keep `site-packages`, so any package installed at image
build time runs with the same authority as the interpreter.

The `runtime`, `runtime-nano`, `micro`, and `nano` variants remove pip,
`ensurepip`, `venv`, headers, and build tools. This reduces what an attacker
can do with the prefix, but it is not a substitute for isolation. Use
`headless` only when you actually need pip and venv.

## TLS and certificates

- The scratch image sets `SSL_CERT_FILE` to its bundled CA file.
- Archives rely on the host trust store and the interpreter's configured
  OpenSSL paths. The conda-linked profiles can record the build environment's
  OpenSSL directory. On a different host, set `SSL_CERT_FILE` (and
  `SSL_CERT_DIR` when needed) to the host CA paths.
- The remote size-profile check loaded 113 CAs from the build environment path
  and 116 CAs from `/etc/ssl/certs/ca-certificates.crt`; HTTPS succeeded in
  both cases. This is a portability caveat, not a certificate-validation
  bypass.

## Supply chain

CPython is pinned by tag, Git commit, and SHA-256. zerodep is pinned by tag and
commit. Distribution archives include the CPython PSF license and the
third-party license inventory. The release workflow checks archive hashes in
its report.

The project does not currently publish SBOM or build-provenance attestations.
Treat archives and images as build artifacts from the documented workflow,
not as independently attested binaries.

## Recommended deployment baseline

- Use a VM or a container with an explicit security profile.
- Run as a non-root UID. The scratch and distroless images use 65532.
- Drop capabilities and set `no_new_privileges` where your runtime supports it.
- Use a read-only root filesystem when the application allows it.
- Set CPU, memory, process, and disk limits outside SnugPy.
- Do not mount the Docker socket or host secrets into an untrusted workload.
- Verify artifact SHA-256 values before deployment.

See [Docker and sandboxes](../guides/docker.md) for image contents and
[Runtime libraries](../reference/runtime-libraries.md) for the external
library inventory.
