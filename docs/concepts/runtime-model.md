# 运行时模型

SnugPy 是围绕固定 CPython 源码树的流水线：

```text
固定 CPython 源码
        |
        v
build profile（编译器、configure 选项、链接环境）
        |
        v
安装前缀
        |
        v
发行过滤（删除文件，保留一致的运行时）
        |
        +--> tar.xz 归档
        +--> Docker 镜像
```

Profile 和发行变体回答不同问题。Profile 决定解释器如何编译；发行变体决定安装前缀中
哪些文件随产物发布。

## Build profile

| Profile | 编译器 | 关键配置 | 用途 |
| --- | --- | --- | --- |
| `baseline` | GCC | 共享 libpython | 参考构建 |
| `size` | GCC `-Os` | 共享 libpython | 面向体积的代码生成 |
| `lto` | GCC `-Os` | `--with-lto` | 体积加链接时优化 |
| `static` | GCC `-Os` | `--disable-shared` | 静态链接 libpython |
| `clang-oz` | Clang `-Oz` | 共享 libpython | 激进体积实验 |
| `lean` | Clang `-Oz` | 删除 C docstring、section GC | 最小共享实验 |
| `static-lean` | Clang `-Oz` | 无共享 libpython、非 PIE、安全 ICF、Debian 12 库 | 发布部署核心 |

`static-lean` 是 0.1.0 的发布 profile。它是非 PIE 可执行文件，安全边界必须使用容器
或 VM。它链接 Debian 12 系统库，而不是 conda-forge 库。

## 发行过滤

打包从一个已 strip 的安装树开始。每个发行变体应用
`configs/distributions.toml` 中的排除列表，然后创建确定性的 `tar.xz` 归档。归档
保留一个顶层目录，并包含 CPython PSF 许可证和第三方许可证清单。

过滤器基于文件。它不重写解释器。因此运行时变体删除测试、头文件和 pip 后，仍保留
CPython 语义和 C 扩展 ABI。

## 安装布局

运行时归档包含正常的 CPython 前缀：

```text
bin/python3.14
lib/libpython3.14.so.1.0      # 仅共享 profile
lib/python3.14/
lib/python3.14/site-packages/ # runtime 变体保留
include/python3.14/           # 仅 headless/headed/test
```

`bin/python3.14` 是解释器。`sys.prefix` 指向解压目录。除非解释器运行在虚拟环境中，
`sys.base_prefix` 等于 `sys.prefix`。

## 外部库

发行归档不捆绑外部 C 库。解释器核心需要 `libc`、`libm` 和动态加载器。可选扩展
模块按 soname 加载库：

- OpenSSL：`_ssl`、`_hashlib`
- SQLite：`_sqlite3`
- zlib、zstd、bz2、lzma、libffi、libuuid

运行时镜像必须提供这些库，或者归档必须在匹配的系统库环境中使用。完整清单和 ABI
门槛见[运行时外部库](../reference/runtime-libraries.md)。

## 构建工作区

| 路径 | 内容 |
| --- | --- |
| `sources/` | 已验证的上游源码树；忽略 |
| `work/` | 每个构建单元的构建树；忽略 |
| `out/` | 每个构建单元的安装前缀；忽略 |
| `dist/` | 发行归档；忽略 |
| `results/` | 每个构建单元的元数据；`summary.csv` 和 `report.md` 被跟踪 |

每个 profile 有独立的构建树、安装前缀、日志和结果目录。一个 profile 失败不会覆盖
正常工作的 profile。
