# 运行时外部库

SnugPy 发行归档不捆绑外部 C 库。解释器核心只链接 C 运行时、`libm` 和动态加载器。
可选原生扩展按 soname 加载库。运行时镜像必须提供这些 soname。

本页记录两种链接环境、`static-lean` ABI 门槛、实测依赖清单和三种运行时镜像策略。

## 两种链接环境

| Profile | 链接来源 | 可移植性 |
| --- | --- | --- |
| `baseline`、`size`、`lto`、`static`、`clang-oz`、`lean` | 工具链前缀中的 conda-forge 库 | 需要匹配的 conda 库或捆绑副本 |
| `static-lean` | Debian 12 系统库 | 需要 Debian 12 库 soname 和下方 ABI 门槛 |

默认 profile 是对比构建。它们的扩展模块链接 conda-forge OpenSSL 3.4 和其他 conda
库，归档不包含这些库。

`static-lean` 是部署 profile。它在 `configs/profiles.toml` 中设置
`external_libs = "system"`，在 `debian:bookworm` 中构建，并链接 Debian 12 系统库。

## 为什么链接器需要显式参数

conda-forge Clang 带有默认配置文件，会注入：

- conda sysroot
- conda include 目录
- conda library 目录
- conda rpath

这些默认值会悄悄优先于 Debian 库。`static-lean` 因此使用：

```text
--no-default-config --gcc-toolchain=/usr
```

`--no-default-config` 禁用 conda 配置文件。`--gcc-toolchain=/usr` 让 Clang 使用
Debian GCC 启动文件和库。Debian 容器必须安装 `gcc` 和 `libc6-dev`；没有系统 CRT
对象，编译器无法链接测试程序。

Profile 还把 `pkg-config` 替换为 `/usr/bin/pkg-config`，并把 `PKG_CONFIG_LIBDIR`
设为 Debian 路径。该 profile 会从 `LIBRARY_PATH` 和 `LD_LIBRARY_PATH` 中移除 conda
前缀。

参数拼写很重要。Clang 接受 `--no-default-config`。单横线形式
`-no-default-config` 会报 `unknown argument`，最终只表现为
`C compiler cannot create executables`。

## ABI 门槛

`scripts/check-abi.sh` 用 `objdump -T` 检查安装前缀中的每个 ELF 文件。当前门槛允许：

| 系列 | 允许版本 |
| --- | --- |
| `GLIBC` | 2.36 |
| `OPENSSL` | 3.0.9 |
| `GLIBCXX` | 3.4.30 |
| `CXXABI` | 1.3.13 |

当前 `static-lean` 归档的实测结果：

```text
OK: OPENSSL max 3.0.0 (allowed 3.0.9)
OK: GLIBC max 2.35 (allowed 2.36)
OK: GLIBCXX not referenced
OK: CXXABI not referenced
```

产物需要 glibc 2.35，尽管 Debian 12 提供 2.36。门槛允许 2.36，因为那是构建平台。
消费者仍必须提供兼容的 OpenSSL 3.0 和 SQLite soname。

## 依赖清单

清单来自在 `debian:bookworm-slim` 中运行的 `static-lean` `runtime` 归档。符号链接
已解析为真实文件。

| SONAME | 字节 | Debian 包 | 加载者 |
| --- | ---: | --- | --- |
| `libcrypto.so.3` | 4,742,424 | `libssl3` | `_ssl`、`_hashlib` |
| `libsqlite3.so.0` | 1,437,848 | `libsqlite3-0` | `_sqlite3` |
| `libzstd.so.1` | 763,816 | `libzstd1` | `_zstd` |
| `libssl.so.3` | 688,160 | `libssl3` | `_ssl` |
| `liblzma.so.5` | 190,456 | `liblzma5` | `_lzma` |
| `libz.so.1` | 121,280 | `zlib1g` | `zlib`、`binascii` |
| `libbz2.so.1.0` | 74,688 | `libbz2-1.0` | `_bz2` |
| `libffi.so.8` | 43,480 | `libffi8` | `_ctypes` |
| `libuuid.so.1` | 34,872 | `libuuid1` | `_uuid` |

可选库总计 8,097,024 字节。`libcrypto` 占 59%。`libc.so.6`、`libm.so.6` 和
`ld-linux-x86-64.so.2` 来自 `libc6`，glibc 基础镜像始终提供。

Debian 12 OpenSSL 3.0 不依赖 brotli。对比 profile 使用的 conda-forge OpenSSL 还会
拉入 brotli，增加约 1 MiB。Debian 部署路径避免了该依赖。

## 运行时镜像策略

SnugPy 有三个运行时 Dockerfile。它们都使用 `static-lean` profile，并运行相同的模块
和 SQLite 烟测。Debian slim 和 distroless 镜像使用 `runtime`；scratch 镜像可以使用
`runtime` 或 `runtime-nano`。

| 镜像 | 发行变体 | 最终字节 | MiB | Shell | 包管理器 |
| --- | --- | ---: | ---: | --- | --- |
| Debian slim | `runtime` | 131,471,769 | 125.38 | 有 | apt |
| Distroless | `runtime` | 75,338,025 | 71.85 | 无 | 无 |
| Scratch | `runtime` | 65,259,602 | 62.24 | 无 | 无 |
| Scratch | `runtime-nano` | 33,500,721 | 31.95 | 无 | 无 |

### Docker Hub 标签

发布工作流发布 `linux/amd64` 的 `static-lean` 镜像：

| 标签 | 发行变体 | Dockerfile |
| --- | --- | --- |
| `oaklight/snugpy:0.1.0` | `runtime-nano` | `runtime-scratch.Dockerfile` |
| `oaklight/snugpy:latest` | `runtime-nano` | `runtime-scratch.Dockerfile` |
| `oaklight/snugpy:0.1.0-runtime` | `runtime` | `runtime-scratch.Dockerfile` |
| `oaklight/snugpy:0.1.0-distroless` | `runtime` | `runtime-distroless.Dockerfile` |
| `oaklight/snugpy:0.1.0-debian` | `runtime` | `runtime.Dockerfile` |

`scripts/publish-images.sh` 构建所有镜像，运行模块和 SQLite 烟测，只有烟测通过后才
推送。`--push` 发布，`--latest` 添加 `latest` 标签。发布工作流通过仓库密钥提供
Docker Hub 凭据。

```bash
SNUGPY_RELEASE=0.1.0 ./scripts/publish-images.sh \
  3.14 static-lean linux-x86_64 \
  --namespace oaklight --tag 0.1.0 --push --latest
```

### Debian slim

`docker/runtime.Dockerfile` 从 `debian:bookworm-slim` 开始，只安装 `libssl3`、
`libsqlite3-0` 和 `netbase`，把 `runtime` 发行变体复制到 `/opt/snugpy`，并设置
`PATH`。`netbase` 提供服务名解析所需的 `/etc/services` 和 `/etc/protocols`。
`libbz2`、`libffi`、`liblzma`、`libuuid`、`libzstd` 和 `zlib1g` 已在 slim 基础镜像
中存在。

Dockerfile 使用多阶段构建：

```dockerfile
FROM ${BASE} AS unpack
ADD ${ARCHIVE} /opt/
RUN mv /opt/snugpy-* /opt/snugpy

FROM ${BASE}
RUN apt-get update && apt-get install -y --no-install-recommends ${PACKAGES} ...
COPY --from=unpack /opt/snugpy /opt/snugpy
```

最终镜像不包含解包阶段。单阶段 Dockerfile 中 `ADD` 后接 `RUN mv` 会保留两份副本。
旧单阶段镜像为 177,391,776 字节，当前多阶段镜像为 131,471,769 字节，减少
45,920,007 字节，即 25.9%。

### Distroless

`docker/runtime-distroless.Dockerfile` 使用
`gcr.io/distroless/cc-debian12:nonroot` 作为最终阶段。Distroless 删除 shell、包
管理器和大部分 Debian 用户态，但仍提供 glibc、`libgcc`、OpenSSL 3 和 CA 证书包。

Debian builder 阶段只安装并复制 distroless 缺少的库：

- `libsqlite3.so.0`
- `libffi.so.8`
- `libbz2.so.1.0`
- `liblzma.so.5`
- `libuuid.so.1`
- `libz.so.1`
- `libzstd.so.1`

镜像以 distroless `nonroot` 用户 UID 65532 运行。

| 组件 | 字节 |
| --- | ---: |
| `gcr.io/distroless/cc-debian12:nonroot` 基础镜像 | 23,667,617 |
| SnugPy `runtime` 安装 | 49,003,968 |
| 复制的库和层开销 | 2,666,440 |
| 最终 distroless 镜像 | 75,338,025 |

Distroless 镜像比 Debian slim 小 56,133,744 字节，缩减 42.7%；比旧单阶段镜像小
57.5%。

CI 在镜像内运行模块和 SQLite 烟测。另有本地检查通过 HTTPS、numpy 2.5.5 和
pandas 3.1.1。

### Scratch

`docker/runtime-scratch.Dockerfile` 使用 `FROM scratch` 组装最终镜像。Debian
builder 阶段只复制：

- 动态加载器、`libc`、`libm`、`libmvec`、`libgcc_s`、`libstdc++`
- OpenSSL、SQLite、zlib、zstd、bz2、lzma、libffi、libuuid
- NSS 解析文件和 `/etc/nsswitch.conf`
- CA 证书包和 OpenSSL 配置
- 完整 tzdata
- `/etc/passwd`、`/etc/group`、`/tmp`、`/home/nonroot`

最终镜像没有 shell、包管理器、编译器、用户态工具或发行版元数据，以 UID 65532 运行。

| 发行变体 | SnugPy 安装 | 根文件系统 | 最终镜像 |
| --- | ---: | ---: | ---: |
| `runtime` | 49,003,968 | 16,255,634 | 65,259,602 |
| `runtime-nano` | 17,245,087 | 16,255,634 | 33,500,721 |

Scratch 根文件系统占 16,255,634 字节。安装的 Python 树决定剩余体积，因此
`runtime-nano` 是带预装包的 agent 沙盒最小镜像。

Scratch `runtime` 比 distroless `runtime` 小 10,078,423 字节，缩减 13.4%。Scratch
`runtime-nano` 比 distroless `runtime` 小 41,837,304 字节，缩减 55.5%；比 Debian
slim `runtime` 小 97,971,048 字节，缩减 74.5%。

Scratch 镜像内本地验证通过：

```text
runtime-ok
OpenSSL 3.0.22
TLSv1.3
dns <resolved address>
tz America/New_York
uid 65532 nonroot
sqlite 1
numpy 2.5.5
pandas 3.1.1
{'a': 3}
```

CI 烟测导入 `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio`、`bz2`、`hashlib`、
`lzma`、`socket`、`uuid`、`zlib` 和 `zoneinfo`，检查
`socket.getservbyname("http", "tcp")`，然后运行 SQLite 查询。DNS、HTTPS 和
numpy/pandas 是单独的本地检查，不是 CI 门槛。

`scripts/image-size.sh` 通过 `IMAGE_DOCKERFILE` 选择 Dockerfile：

```bash
IMAGE_DOCKERFILE=docker/runtime-scratch.Dockerfile \
  ./scripts/image-size.sh 3.14 static-lean linux-x86_64 \
    debian:bookworm-slim runtime-nano
```

## 后续选项

- 离线变体：删除 `_ssl` 和 `_hashlib`，去掉 `libssl` 和 `libcrypto`，节省 5.4 MiB。
  这会破坏 HTTPS，需要单独的发行变体名称。
- 最小 SQLite：把精简 amalgamation 编译进 `_sqlite3`。这会去掉 1.4 MiB 系统依赖，
  但增加构建期 SQLite 固定版本。
- 最小 OpenSSL：构建不带 legacy provider、engine、测试、文档、zstd 或 brotli 的固定
  OpenSSL。当前 Debian `libcrypto` 为 4.7 MiB，是外部库体积的主要部分。
- 精简 tzdata：只保留部署需要的时区。完整 tzdata 约 1.3 MiB。
- 固定基础镜像：把 Debian 和 distroless 镜像 digest 与归档哈希一起记录，保证可复现。

每次改动后重新测量：

```bash
./scripts/image-size.sh 3.14 static-lean linux-x86_64 \
  debian:bookworm-slim runtime
IMAGE_DOCKERFILE=docker/runtime-scratch.Dockerfile \
  ./scripts/image-size.sh 3.14 static-lean linux-x86_64 \
  debian:bookworm-slim runtime-nano
```
