# 安全与沙盒限制

SnugPy 是运行时发行工具，不是安全边界。它不增加系统调用过滤、资源治理或应用
沙盒。不可信代码应在你管理的容器、VM 或其他隔离层中运行。

## 镜像提供的能力

| 镜像 | Shell | 包管理器 | 用户 | 说明 |
| --- | --- | --- | --- | --- |
| Debian slim | 有 | apt | 默认 root | 通用基础镜像，体积最大 |
| Distroless | 无 | 无 | `nonroot`，UID 65532 | glibc 和 CA 证书，最小用户态 |
| Scratch | 无 | 无 | UID 65532 | 固定库集合，无 shell 和工具 |

scratch 镜像只包含动态加载器、文档列出的运行时库、NSS 文件、CA 证书、tzdata、
`/etc/passwd`、`/etc/group`、`/tmp` 和 `/home/nonroot`。它的 `ENTRYPOINT` 是
`python3.14`。镜像中没有可 exec 的 shell，也没有可在运行时安装工具的包管理器。

这些属性减少镜像内容，但不是沙盒策略。Dockerfile 没有配置 seccomp、AppArmor、
SELinux、capabilities、只读文件系统或 CPU/内存限制。请在 `docker run`、编排
系统或 VM 配置中施加这些控制。

## `static-lean` 是非 PIE

发布 profile 使用 `-no-pie` 链接解释器。这减少了动态重定位和体积，但主可执行
文件不使用 PIE 地址随机化。只在容器或 VM 构成安全边界的环境中使用它。

`static-lean` 的其他构建取舍也不是安全特性：`--gc-sections`、安全 ICF、隐藏
可见性和无 unwind 表。使用安全 ICF 是因为激进 ICF 会合并被取地址的类型槽函数，
导致 CPython 回归测试失败。

## 文件系统和网络行为

CPython 可以读写文件系统、打开 socket、创建进程和加载原生扩展。SnugPy 不限制
这些操作。`runtime` 变体保留 `site-packages`，镜像构建时安装的任何包都以解释器
相同的权限运行。

`runtime`、`runtime-nano`、`micro` 和 `nano` 变体移除了 pip、`ensurepip`、`venv`、
头文件和构建工具。这减少了前缀可被利用的能力，但不能替代隔离。只有确实需要
pip 和 venv 时才使用 `headless`。

## TLS 和证书

- scratch 镜像把 `SSL_CERT_FILE` 设为内置 CA 文件。
- 归档依赖宿主信任库和解释器配置的 OpenSSL 路径。conda 链接的 profile 可能记录
  构建环境的 OpenSSL 目录。在缺少该路径的宿主上，把 `SSL_CERT_FILE`（必要时
  还有 `SSL_CERT_DIR`）设为宿主 CA 路径。
- 远端 `size` 检查从构建环境路径加载了 113 个 CA，从
  `/etc/ssl/certs/ca-certificates.crt` 加载了 116 个 CA；两种情况下 HTTPS 都
  成功。这是可移植性注意事项，不是证书校验绕过。

## 供应链

CPython 按 tag、Git commit 和 SHA-256 固定。zerodep 按 tag 和 commit 固定。
发行归档包含 CPython PSF 许可证和第三方许可证清单。发布工作流的报告记录归档
哈希。

项目目前不发布 SBOM 或构建来源证明。请把归档和镜像视为文档所述工作流产出的
构建产物，而不是经过独立证明的二进制。

## 推荐部署基线

- 使用 VM，或使用带显式安全配置的容器。
- 以非 root UID 运行。scratch 和 distroless 镜像使用 65532。
- 在运行时支持时删除 capabilities 并设置 `no_new_privileges`。
- 应用允许时使用只读根文件系统。
- 在 SnugPy 之外设置 CPU、内存、进程和磁盘限制。
- 不要把 Docker socket 或宿主密钥挂进不可信工作负载。
- 部署前校验归档 SHA-256。

参见 [Docker 与沙盒](../guides/docker.md)了解镜像内容，参见
[运行时外部库](../reference/runtime-libraries.md)了解外部库清单。
