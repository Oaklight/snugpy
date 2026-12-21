# 版本与发行矩阵

本页汇总 SnugPy 当前构建的内容。它覆盖一个固定 CPython 版本和五个原生目标
定义；只有 `linux-x86_64` 已批准发布。新的 CPython 次版本是独立构建矩阵，
不是配置开关。

快照来源：

- 其他 profile 指标：CI run `45948508874`，`main`，commit `39329e3`。
- `static-lean` 指标、镜像体积和发布门禁：benchmark run `46067091932`，
  commit `9e6fc6b`。
- 原生平台构建：workflow run `46144504007`，commit `b8e2d8f`。
- 已提交的 `results/report.md`：生成于 2026-11-28。

已提交的 results 是快照，不是实时测量。2026-12-19 的 `rbh101` 远端审计提供
了额外且范围独立的证据。

## 支持的 Python 版本

| Python | 角色 | 状态 |
| --- | --- | --- |
| 3.10 | SnugPy 工具链和固定 zerodep 的最低版本；计划中的发行目标 | 计划中 |
| 3.11 | 计划中的发行目标 | 计划中 |
| 3.12 | 当前工具链解释器；计划中的发行目标 | 计划中 |
| 3.13 | 计划中的发行目标 | 计划中 |
| 3.14.9 | 固定构建目标 | 已构建、完整测试、`static-lean` 可发布 |

后续发行目标依次是 CPython 3.13、3.12、3.11 和 3.10。3.10 下限是工具链要求，
不表示已有 3.10 发行版。每个构建的 CPython 次版本都有独立的固定源码归档、
构建前缀、扩展 ABI、测试矩阵和发布决策。

## 平台

| 平台 | Runner | 状态 |
| --- | --- | --- |
| `linux-x86_64` | `ubuntu-24.04` | 已构建、完整测试、已批准发布 |
| `linux-arm64` | `ubuntu-24.04-arm` | CI 构建并烟测；发布批准待定 |
| `macos-arm64` | `macos-15` | CI 构建并烟测；发布批准待定 |
| `macos-x86_64` | `macos-15-intel` | CI 构建并烟测；发布批准待定 |
| `windows-x86_64` | `windows-2025` | CI 构建并烟测；发布批准待定 |

Linux `static-lean` 在 `debian:bookworm` 中构建；Linux ARM64 在 ARM64 runner
上使用同一容器。macOS 使用原生 Clang 和 Homebrew 依赖；归档仍按绝对路径引用
Homebrew dylib。Windows 使用 CPython `PCbuild` 和 `PC/layout` 配合 MSVC，交付
`tar.xz` 布局而非安装器。Docker 只用于 Linux。

## 构建 profile

已安装和归档字节使用默认 `headless` 发行变体。启动时间是热缓存
`python -c pass` 的中位数。RSS 是同一命令的峰值。

| Profile | Headless 已安装 | Headless 归档 | 启动 | RSS |
| --- | ---: | ---: | ---: | ---: |
| `baseline` | 71,938,414 | 12,364,144 | 9.273 ms | 10,280 KiB |
| `size` | 69,929,173 | 11,752,804 | 9.609 ms | 9,060 KiB |
| `lto` | 69,716,861 | 11,721,212 | 10.716 ms | 8,872 KiB |
| `static` | 69,850,724 | 11,743,108 | 9.944 ms | 8,860 KiB |
| `clang-oz` | 69,796,546 | 11,757,624 | 10.398 ms | 8,736 KiB |
| `lean` | 68,408,095 | 11,453,428 | 10.325 ms | 8,344 KiB |
| `static-lean` | 69,146,001 | 11,396,640 | 13.873 ms | 7,516 KiB |

`static-lean` 是唯一具备发布资格的 profile。Benchmark run `46067091932` 通过
完整 CPython 回归套件和带网络访问的 `zerodep` 测试（`eligible: true`，无失败
或跳过）。其他六个 profile 仍只运行烟测，保持实验状态。

启动中位数在不同 CI 运行之间会相差数毫秒，只能作数量级参考，不能作为稳定
排名。已安装和归档体积在不同运行间稳定。

### 核心指标注意事项

CI 快照的 `core` 列未在此列出，因为它低估运行时。`metrics.py` 匹配
`libpython*.so`，却不匹配 `libpython3.14.so.1.0`，同时计入较小的
`libpython3.so` 链接器 shim。得到的 `core_stripped_bytes` 是启动器加 shim。
报告的 Pareto 前沿使用同一个值。

远端验证的修正值：

| Profile | 解释器 + libpython，未 strip | Strip 后 | 范围 |
| --- | ---: | ---: | --- |
| `size` | 25,910,656 | 4,949,952 | 启动器加 `libpython3.14.so.1.0` |
| `lean`（原始） | 20,081,296 | 4,209,856 | 同一范围；strip 值来自 headless 树 |
| `static` | 25,785,776 | 4,857,280 | 静态 libpython 可执行文件 |

不要把这些远端值直接与 CI 表对比；它们来自不同宿主和 commit。

## 发行变体

单元格为已安装体积 / 归档体积，单位 MiB。每个 profile 都从同一棵 strip 安装
树生成全部七个变体。

| Profile | `headed` | `headless` | `micro` | `nano` | `runtime` | `runtime-nano` | `test` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline` | 77.2 / 12.8 | 68.6 / 11.8 | 49.5 / 7.2 | 20.6 / 4.5 | 49.5 / 7.2 | 20.6 / 4.5 | 237.3 / 27.0 |
| `size` | 75.3 / 12.2 | 66.7 / 11.2 | 47.6 / 6.6 | 18.7 / 3.9 | 47.6 / 6.6 | 18.7 / 3.9 | 233.3 / 26.2 |
| `lto` | 75.1 / 12.2 | 66.5 / 11.2 | 47.4 / 6.6 | 18.5 / 3.9 | 47.4 / 6.6 | 18.5 / 3.9 | 286.3 / 64.2 |
| `static` | 75.2 / 12.2 | 66.6 / 11.2 | 47.5 / 6.6 | 18.6 / 3.9 | 47.5 / 6.6 | 18.6 / 3.9 | 241.0 / 26.2 |
| `clang-oz` | 75.1 / 12.2 | 66.6 / 11.2 | 47.4 / 6.6 | 18.6 / 3.9 | 47.4 / 6.6 | 18.6 / 3.9 | 233.1 / 26.3 |
| `lean` | 73.8 / 11.9 | 65.2 / 10.9 | 46.2 / 6.3 | 17.3 / 3.6 | 46.2 / 6.3 | 17.3 / 3.6 | 232.8 / 26.0 |
| `static-lean` | 74.5 / 11.9 | 65.9 / 10.9 | 46.7 / 6.3 | 16.4 / 3.5 | 46.7 / 6.3 | 16.4 / 3.6 | 242.3 / 26.0 |

`lto` 的 `test` 归档为 64.2 MiB，是异常值。其他 `test` 归档都接近 26 MiB。
把它作为基线前需要先调查。

## `static-lean` 发行详情

| 发行变体 | 已安装字节 | 归档字节 | 烟测导入 |
| --- | ---: | ---: | --- |
| `headed` | 78,112,743 | 12,450,960 | `ssl`、`sqlite3`、`ctypes`、`tkinter` |
| `headless` | 69,146,001 | 11,396,640 | `ssl`、`sqlite3`、`ctypes` |
| `micro` | 49,003,849 | 6,568,892 | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` |
| `nano` | 17,244,968 | 3,722,400 | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` |
| `runtime` | 49,003,968 | 6,563,328 | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` |
| `runtime-nano` | 17,245,087 | 3,724,212 | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` |
| `test` | 254,108,716 | 27,283,788 | `ssl`、`sqlite3`、`ctypes`、`test` |

`runtime` 是 agent 沙盒目标。它保留 `site-packages`，镜像构建时安装的
`numpy`/`pandas` 会保留，同时移除 `pip`、`ensurepip`、头文件和构建文件。

`runtime-nano` 是紧凑 agent 沙盒目标。它保留 `site-packages`，但移除标准库
和已安装包的 `__pycache__`。导入时按需编译。它的已安装树比 `runtime` 小
31,758,881 字节。`nano` 仍是最小仅标准库变体，已安装树比 `runtime-nano` 小
119 字节。

## 运行时镜像体积

测量使用 `linux-x86_64` 上的 `static-lean`。

| 镜像 | 发行变体 | 最终字节 | MiB | Shell | 包管理器 |
| --- | --- | ---: | ---: | --- | --- |
| Debian slim | `runtime` | 131,471,769 | 125.38 | 有 | apt |
| Distroless | `runtime` | 75,338,025 | 71.85 | 无 | 无 |
| Scratch | `runtime` | 65,259,602 | 62.24 | 无 | 无 |
| Scratch | `runtime-nano` | 33,500,721 | 31.95 | 无 | 无 |

scratch 根文件系统贡献 16,255,634 字节。它只包含 `libc`、`libm`、`libmvec`、
`libgcc_s`、`libstdc++`、文档列出的可选库、NSS 文件、CA 证书、tzdata 和最小
运行时目录。它以 UID 65532 运行。

## `static-lean` 使用的外部库

解释器核心只需要 `libc`、`libm` 和动态加载器。可选扩展按 soname 加载：

| SONAME | 字节 | Debian 包 | 使用者 |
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

可选库合计 8,097,024 字节。`libcrypto` 占 59%。ABI 门禁和镜像策略见
[运行时外部库](runtime-libraries.md)。

## 复现

完整命令序列见[基准测试与复现](../guides/benchmarks.md)，包括 `static-lean`
的 Debian 12 要求和镜像测量命令。
