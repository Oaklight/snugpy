# 运行时模型

SnugPy 是围绕固定 CPython 源码树的流水线：

```text
固定的 CPython 源码
        |
        v
构建 profile（编译器、configure 参数、链接环境）
        |
        v
安装前缀
        |
        v
发行过滤（移除文件，保留一致的运行时）
        |
        +--> tar.xz 归档
        +--> Docker 镜像
```

profile 和发行变体回答不同问题。profile 决定解释器如何编译。发行变体决定哪些
安装文件交付给用户。

## 构建 profile

| Profile | 编译器 | 关键配置 | 用途 |
| --- | --- | --- | --- |
| `baseline` | GCC | 共享 libpython，上游优化 | 参考构建 |
| `size` | GCC `-Os` | 共享 libpython | 面向体积的代码生成 |
| `lto` | GCC `-Os` | `--with-lto`，共享 libpython | 体积加链接时优化 |
| `static` | GCC `-Os` | `--disable-shared` | 静态 libpython 链接；不是完全静态的系统二进制 |
| `clang-oz` | Clang `-Oz` | 共享 libpython | Clang 体积实验 |
| `lean` | Clang `-Oz` | `--gc-sections` | 共享体积实验；当前 `main` 已恢复 docstring |
| `static-lean` | Clang `-Oz` | 静态 libpython、`--without-doc-strings`、非 PIE、安全 ICF、Debian 12 库 | 发布部署核心 |
| `macos-static` | Clang `-Os` | 静态 libpython，环境库 | macOS 原生 CI |
| `windows-release` | MSVC | `PCbuild` Release、`PC/layout` | Windows 原生 CI |

`clang-oz`、`lean` 和 `static-lean` 在 `configs/profiles.toml` 中标记为
`experimental`。该标记是元数据；发布批准是 `configs/release-selection.toml`
中的独立决策。只有 `linux-x86_64` 上的 `static-lean` 已批准。

`static-lean` 是非 PIE 可执行文件，容器或 VM 必须构成安全边界。它链接 Debian
12 系统库，而不是 conda-forge 库。`static` 把 libpython 链接进可执行文件，但
仍动态使用系统库。

`lean` 已不再传 `--without-doc-strings`；`static-lean` 仍传。修复后 `lean` 的
torch 证据来自隔离重建。参见 [H100 上的 PyTorch](../guides/torch-h100.md)。

## 发行过滤

打包从一棵 strip 后的安装树开始。每个发行变体应用
`configs/distributions.toml` 的排除列表，然后生成确定性 `tar.xz` 归档。归档
保留一个顶层目录，并包含 CPython PSF 许可证和第三方许可证清单。

过滤基于文件，不重写解释器。因此运行时变体在移除测试、头文件和 pip 后仍保留
CPython 语义和 C 扩展 ABI。

## 安装布局

运行时归档包含正常 CPython 前缀：

```text
bin/python3.14
lib/libpython3.14.so.1.0      # 仅共享 profile
lib/libpython3.so             # 链接器名称，不是运行时库
lib/python3.14/
lib/python3.14/site-packages/ # runtime 变体保留
include/python3.14/           # 仅 headless/headed/test
```

`bin/python3.14` 是解释器。`sys.prefix` 指向解压目录。不在虚拟环境中时，
`sys.base_prefix` 等于 `sys.prefix`。

## 核心体积不等于启动器体积

`metrics.json` 的 `core` 指标是启动器加 shim 的测量。它因后缀为 `.0` 而漏掉
`libpython3.14.so.1.0`。对比请使用已安装和归档体积。远端 `size` 构建的解释器
加 libpython 为 25,910,656 字节（未 strip），strip 后 4,949,952 字节。
`libpython3.so` shim 为 15,368 字节，`python3.14` 不加载它。

完整范围和测量 bug 见[基准测试](../guides/benchmarks.md)。

## 外部库

发行归档不捆绑外部 C 库。解释器核心需要 `libc`、`libm` 和动态加载器。可选
扩展按 soname 加载库：

- OpenSSL：`_ssl` 和 `_hashlib`
- SQLite：`_sqlite3`
- zlib、zstd、bz2、lzma、libffi 和 libuuid

运行时镜像必须提供这些库，或归档必须与匹配的系统库一起使用。准确清单和 ABI
门禁见[运行时外部库](../reference/runtime-libraries.md)。

## 构建工作区

| 路径 | 内容 |
| --- | --- |
| `sources/` | 已验证的上游源码树；忽略 |
| `work/` | 各单元构建树；忽略 |
| `out/` | 各单元安装前缀；忽略 |
| `dist/` | 发行归档；忽略 |
| `results/` | 各单元元数据；`summary.csv` 和 `report.md` 纳入版本控制 |

每个 profile 有独立的工作树、安装前缀、日志和结果目录。失败的 profile 不会
覆盖可用的 profile。
