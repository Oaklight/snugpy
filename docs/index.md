# SnugPy

**完整 Python，更小体积。**

SnugPy 把固定版本的 CPython 源码转换成可部署运行时。它保留 Python 语言、核心标准库
和 CPython C 扩展 ABI，删除运行时不需要的文件：测试、开发归档、头文件、IDLE、Tk、
pip，以及在允许的变体中删除预编译字节码。

当前发布的最小运行时变体 `runtime-nano` 安装后为 16.4 MiB，压缩后为 3.5 MiB。同一
`static-lean` 流水线生成的完整 CPython `test` 构建安装后为 242.3 MiB，压缩后为
26.0 MiB。

!!! note "当前版本"

    SnugPy 0.1.0 基于 CPython 3.14.9。`linux-x86_64` 是唯一批准发布的平台。原生 CI
    已构建 `linux-arm64`、`macos-arm64`、`macos-x86_64` 和 `windows-x86_64`，但这些
    产物尚未批准发布。

## 概览

| 属性 | SnugPy 0.1.0 |
| --- | --- |
| 实现 | CPython 3.14.9 |
| 兼容性 | 完整 CPython 语言和 C 扩展 ABI |
| 最小运行时 | `runtime-nano`：安装 16.4 MiB，归档 3.5 MiB |
| 相对完整 CPython 的缩减 | 安装体积 93.2%，归档体积 86.4% |
| Agent 沙盒镜像 | 31.95 MiB `scratch` 镜像 |
| 发布目标 | `linux-x86_64` |
| 原生构建目标 | `linux-arm64`、`macos-arm64`、`macos-x86_64`、`windows-x86_64` |

## 从这里开始

| 我想…… | 阅读 |
| --- | --- |
| 安装 CLI 或运行时 | [安装](getting-started/installation.md) |
| 运行第一条命令 | [快速开始](getting-started/quickstart.md) |
| 选择运行时变体 | [选择发行变体](getting-started/distributions.md) |
| 理解构建流程 | [运行时模型](concepts/runtime-model.md) |
| 查看 Python 和平台支持 | [版本矩阵](reference/version-matrix.md) |
| 使用 Docker 沙盒 | [Docker 与沙盒](guides/docker.md) |
| 使用 conda | [Conda](guides/conda.md) |

## SnugPy 是什么

SnugPy 是围绕 CPython 的构建和打包系统，不是新的 Python 实现。解释器仍然报告
CPython `3.14.9`，加载 CPython 扩展模块，使用 CPython 标准库。体积缩减来自编译
选项，以及删除运行时不需要的文件。

## SnugPy 不做什么

- 它不是安全沙盒本身。`static-lean` 是非 PIE 可执行文件，安全边界应使用容器或 VM。
- 当 Python 子集足够时，它不是 MicroPython、PocketPy 或 Monty 的替代品。SnugPy
  保留完整 CPython 兼容性。
- 在 `runtime`、`runtime-nano`、`micro` 和 `nano` 变体中，它不是包安装器。这些
  变体删除 pip 和 `ensurepip`。
- 它尚未在 `linux-x86_64` 之外发布。
