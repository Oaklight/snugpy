# 版本与发行矩阵

本页汇总 SnugPy 当前构建的全部内容。当前只有一个固定 CPython 版本和五个原生目标
定义；只有 `linux-x86_64` 已批准发布。新的 CPython 次版本是独立构建矩阵，不是配置
开关。

快照来源：

- 其他 profile 指标：CI run `45948508874`，`main`，commit `39329e3`
- `static-lean` 指标、镜像大小和发布门槛：benchmark run `46067091932`，commit `9e6fc6b`
- 原生平台构建：workflow run `46144504007`，commit `b8e2d8f`
- CPython `3.14.9`
- 发布目标 `linux-x86_64`
- 原生构建目标：`linux-arm64`、`macos-arm64`、`macos-x86_64`、`windows-x86_64`
- Profile：九个
- 每个 profile 的发行变体：七个

## 支持的 Python 版本

| Python | 角色 | 状态 |
| --- | --- | --- |
| 3.10 | 计划发行目标；SnugPy 工具链和固定 `zerodep` 的最低版本 | 计划中 |
| 3.11 | 计划发行目标 | 计划中 |
| 3.12 | 当前工具链解释器；计划发行目标 | 计划中 |
| 3.13 | 计划发行目标 | 计划中 |
| 3.14.9 | 固定构建目标 | 已构建、完整测试，`static-lean` 具备发布资格 |

下一个发行目标是 CPython 3.13、3.12、3.11、3.10，按此顺序添加。3.10 下限是工具链
要求，不代表已经有 3.10 发行版。每个 CPython 次版本都需要独立源码固定、构建前缀、
扩展 ABI、测试矩阵和发布决定。

## 平台

| 平台 | Runner | 状态 |
| --- | --- | --- |
| `linux-x86_64` | `ubuntu-24.04` | 已构建、完整测试、已批准发布 |
| `linux-arm64` | `ubuntu-24.04-arm` | CI 已构建和烟测；等待发布批准 |
| `macos-arm64` | `macos-15` | CI 已构建和烟测；等待发布批准 |
| `macos-x86_64` | `macos-15-intel` | CI 已构建和烟测；等待发布批准 |
| `windows-x86_64` | `windows-2025` | CI 已构建和烟测；等待发布批准 |

Linux `static-lean` 在 `debian:bookworm` 中构建；Linux ARM64 在 ARM64 runner 上使用
同一容器。macOS 使用原生 Clang 和 Homebrew 依赖，归档仍按绝对路径引用 Homebrew
dylib。Windows 使用 MSVC 的 CPython `PCbuild` 和 `PC/layout`，产物是 `tar.xz`
布局，不是安装器。Docker 只用于 Linux。

## Build profile

核心字节包括可执行文件和存在的 `libpython`。安装和归档字节使用默认 `headless`
发行变体。启动时间是热缓存 `python -c pass` 的中位数。RSS 是同一命令的峰值。

| Profile | Core stripped | 相对 baseline | Headless 安装 | Headless 归档 | 启动 | RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline` | 6,384,032 | +0.00% | 71,938,414 | 12,364,144 | 9.273 ms | 10,280 KiB |
| `size` | 5,090,400 | -20.26% | 69,929,173 | 11,752,804 | 9.609 ms | 9,060 KiB |
| `lto` | 4,968,224 | -22.18% | 69,716,861 | 11,721,212 | 10.716 ms | 8,872 KiB |
| `static` | 5,009,472 | -21.53% | 69,850,724 | 11,743,108 | 9.944 ms | 8,860 KiB |
| `clang-oz` | 5,025,184 | -21.29% | 69,796,546 | 11,757,624 | 10.398 ms | 8,736 KiB |
| `lean` | 4,223,984 | -33.84% | 68,408,095 | 11,453,428 | 10.325 ms | 8,344 KiB |
| `static-lean` | 3,686,520 | -42.25% | 69,146,001 | 11,396,640 | 13.873 ms | 7,516 KiB |

`static-lean` 是最小 profile，也是唯一链接 Debian 12 系统库而不是 conda-forge
工具链库的 profile。它是非 PIE 可执行文件，安全边界必须使用容器或 VM。

`static-lean` 是 0.1.0 的发布候选。Benchmark run `46067091932` 通过完整 CPython
回归和带网络访问的 `zerodep` 测试（`eligible: true`，无失败或跳过）。其他六个
profile 仍只跑烟测，保持实验状态。

启动中位数在不同 CI run 之间会波动几毫秒。把它当作数量级指标，不要当作稳定排名。
Core、安装和归档体积在不同 run 之间稳定。

## 发行变体

单元格为安装体积 / 归档体积，单位 MiB。每个 profile 从同一个 strip 安装树生成全部
七个变体。

| Profile | `headed` | `headless` | `micro` | `nano` | `runtime` | `runtime-nano` | `test` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline` | 77.2 / 12.8 | 68.6 / 11.8 | 49.5 / 7.2 | 20.6 / 4.5 | 49.5 / 7.2 | 20.6 / 4.5 | 237.3 / 27.0 |
| `size` | 75.3 / 12.2 | 66.7 / 11.2 | 47.6 / 6.6 | 18.7 / 3.9 | 47.6 / 6.6 | 18.7 / 3.9 | 233.3 / 26.2 |
| `lto` | 75.1 / 12.2 | 66.5 / 11.2 | 47.4 / 6.6 | 18.5 / 3.9 | 47.4 / 6.6 | 18.5 / 3.9 | 286.3 / 64.2 |
| `static` | 75.2 / 12.2 | 66.6 / 11.2 | 47.5 / 6.6 | 18.6 / 3.9 | 47.5 / 6.6 | 18.6 / 3.9 | 241.0 / 26.2 |
| `clang-oz` | 75.1 / 12.2 | 66.6 / 11.2 | 47.4 / 6.6 | 18.6 / 3.9 | 47.4 / 6.6 | 18.6 / 3.9 | 233.1 / 26.3 |
| `lean` | 73.8 / 11.9 | 65.2 / 10.9 | 46.2 / 6.3 | 17.3 / 3.6 | 46.2 / 6.3 | 17.3 / 3.6 | 232.8 / 26.0 |
| `static-lean` | 74.5 / 11.9 | 65.9 / 10.9 | 46.7 / 6.3 | 16.4 / 3.5 | 46.7 / 6.3 | 16.4 / 3.6 | 242.3 / 26.0 |

`lto` 的 `test` 归档 64.2 MiB 是异常值。其他 `test` 归档都接近 26 MiB。把它作为
baseline 前先调查。

## `static-lean` 发行明细

| 发行变体 | 安装字节 | 归档字节 | 烟测导入 |
| --- | ---: | ---: | --- |
| `headed` | 78,112,743 | 12,450,960 | `ssl`、`sqlite3`、`ctypes`、`tkinter` |
| `headless` | 69,146,001 | 11,396,640 | `ssl`、`sqlite3`、`ctypes` |
| `micro` | 49,003,849 | 6,568,892 | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` |
| `nano` | 17,244,968 | 3,722,400 | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` |
| `runtime` | 49,003,968 | 6,563,328 | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` |
| `runtime-nano` | 17,245,087 | 3,724,212 | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` |
| `test` | 254,108,716 | 27,283,788 | `ssl`、`sqlite3`、`ctypes`、`test` |

`runtime` 是 agent 沙盒目标。它保留 `site-packages`，因此镜像构建阶段安装的
numpy/pandas 会保留，同时删除 pip、`ensurepip`、头文件和构建文件。

`runtime-nano` 是紧凑 agent 沙盒目标。它保留 `site-packages`，但删除标准库和已安装
包中的 `__pycache__`。导入时编译。它的安装树比 `runtime` 小 31,758,881 字节。
`nano` 仍是最小的仅标准库变体，安装树比 `runtime-nano` 小 119 字节。

## 运行时镜像体积

测量使用 `linux-x86_64` 上的 `static-lean`。三个 `runtime` 镜像包含 49,003,968
安装字节。scratch `runtime-nano` 镜像包含 17,245,087 安装字节。

| 镜像 | 发行变体 | 最终字节 | MiB | Shell | 包管理器 |
| --- | --- | ---: | ---: | --- | --- |
| Debian slim | `runtime` | 131,471,769 | 125.38 | 有 | apt |
| Distroless | `runtime` | 75,338,025 | 71.85 | 无 | 无 |
| Scratch | `runtime` | 65,259,602 | 62.24 | 无 | 无 |
| Scratch | `runtime-nano` | 33,500,721 | 31.95 | 无 | 无 |

Scratch `runtime` 比 distroless `runtime` 小 10,078,423 字节，缩减 13.4%。Scratch
`runtime-nano` 比 distroless `runtime` 小 41,837,304 字节，缩减 55.5%；比 Debian
slim `runtime` 小 97,971,048 字节，缩减 74.5%。

### Scratch 根文件系统

| 组件 | 字节 | MiB |
| --- | ---: | ---: |
| SnugPy `runtime` 或 `runtime-nano` 安装 | 变化 | 变化 |
| 共享库、加载器、CA 证书、tzdata、NSS、运行时文件 | 16,255,634 | 15.50 |
| 最终 scratch 镜像 | 安装 + 16,255,634 | |

Scratch 根文件系统只包含：

- `libc`、`libm`、`libmvec`、`libgcc_s`、`libstdc++`
- OpenSSL、SQLite、zlib、zstd、bz2、lzma、libffi、libuuid
- NSS 解析文件和 `/etc/nsswitch.conf`
- CA 证书包和 OpenSSL 配置
- 完整 tzdata
- `/etc/passwd`、`/etc/group`、`/tmp`、`/home/nonroot`

它没有 shell、包管理器、编译器、用户态工具或发行版元数据，以 UID 65532 运行。
HTTPS、DNS、SQLite 写入、`ctypes`、压缩模块、时区、numpy 2.5.5 和 pandas 3.1.1
已通过本地验证。

## `static-lean` 使用的外部库

解释器核心只需要 `libc`、`libm` 和动态加载器。可选扩展在运行时按 soname 加载：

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

可选库总计 8,097,024 字节。`libcrypto` 占 59%。ABI 门槛和镜像策略见
[运行时外部库](runtime-libraries.md)。

## 复现

```bash
./scripts/fetch.sh 3.14 --zerodep
./scripts/build.sh 3.14 static-lean linux-x86_64 --jobs "$(nproc)"
./scripts/test.sh 3.14 static-lean linux-x86_64 --smoke
./scripts/package.sh 3.14 static-lean linux-x86_64
./scripts/measure.sh 3.14 static-lean linux-x86_64 --runs 5
./scripts/check-abi.sh out/v3.14.9/linux-x86_64/static-lean
./scripts/image-size.sh 3.14 static-lean linux-x86_64 \
  debian:bookworm-slim runtime
IMAGE_DOCKERFILE=docker/runtime-distroless.Dockerfile \
  ./scripts/image-size.sh 3.14 static-lean linux-x86_64 \
  gcr.io/distroless/cc-debian12:nonroot runtime
IMAGE_DOCKERFILE=docker/runtime-scratch.Dockerfile \
  ./scripts/image-size.sh 3.14 static-lean linux-x86_64 \
  debian:bookworm-slim runtime-nano
```
