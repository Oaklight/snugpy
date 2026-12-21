# SnugPy

**完整的 Python，紧凑的体积。**

SnugPy 从固定的 CPython 3.14.9 源码树构建可部署运行时。它保留 Python 语言、
核心标准库和 CPython C 扩展 ABI，移除运行时不需要的文件：测试、开发归档、
头文件、IDLE、Tk、pip，以及 nano 变体中的预编译字节码。

!!! note "当前发布"

    SnugPy 0.1.0 面向 CPython 3.14.9。`linux-x86_64` 上的 `static-lean` 是
    唯一已批准发布的构建单元。`linux-arm64`、`macos-arm64`、`macos-x86_64`
    和 `windows-x86_64` 有原生 CI 构建，但产物尚未批准发布。

## 概览

| 属性 | 已验证值 |
| --- | --- |
| 产品 / 运行时 | `snugpy 0.1.0` / CPython `3.14.9` |
| 兼容性 | 完整 CPython 语言和 C 扩展 ABI |
| 带 `site-packages` 的 agent 运行时 | `runtime-nano`：已安装 17,245,087 字节，归档 3,724,212 字节 |
| 最小仅标准库变体 | `nano`：已安装 17,244,968 字节，归档 3,722,400 字节 |
| 完整 CPython `test` 构建 | 已安装 254,108,716 字节，归档 27,283,788 字节 |
| Scratch agent 镜像 | 33,500,721 字节（31.95 MiB），`runtime-nano` |
| 发布目标 | `linux-x86_64`，`static-lean` |
| 原生 CI 目标 | `linux-arm64`、`macos-arm64`、`macos-x86_64`、`windows-x86_64` |

体积数据来自 `static-lean` 的已提交 CI 快照，不是实时测量。范围和复现命令
见[基准测试](guides/benchmarks.md)。

## 从这里开始

| 我想…… | 阅读 |
| --- | --- |
| 安装 CLI 或运行时 | [安装](getting-started/installation.md) |
| 运行第一条命令 | [快速开始](getting-started/quickstart.md) |
| 选择运行时变体 | [选择发行变体](getting-started/distributions.md) |
| 理解构建流水线 | [架构](concepts/architecture.md) |
| 使用 pip 或 venv | [pip 与 venv](guides/pip-venv.md) |
| 查看沙盒限制 | [安全与沙盒限制](concepts/security.md) |
| 查看 PyTorch H100 证据 | [H100 上的 PyTorch](guides/torch-h100.md) |
| 查看 JIT 状态 | [JIT 实验](guides/jit.md) |
| 复现测量 | [基准测试](guides/benchmarks.md) |
| 查询命令 | [CLI 与 Make 目标](reference/cli.md) |

## SnugPy 是什么

SnugPy 是围绕 CPython 的构建、验证、打包和测量系统。解释器仍报告 CPython
3.14.9，加载 CPython 扩展模块，使用 CPython 标准库。体积缩减来自编译器设置
和移除运行时不需要的文件。

## SnugPy 不是什么

- 它不是安全沙盒。`static-lean` 是非 PIE 可执行文件。请把容器或 VM 作为安全
  边界。
- 当 Python 子集已经足够时，它不替代 MicroPython、PocketPy 或 Monty。SnugPy
  保留完整 CPython 兼容性。
- 在 `runtime`、`runtime-nano`、`micro` 和 `nano` 中，它不是包安装器。这些
  变体移除了 pip 和 `ensurepip`。
- 它尚未在 `linux-x86_64` 之外发布。

## 证据状态

- 发布：`static-lean` 在记录的 benchmark 运行中通过完整 CPython 3.14.9 回归
  和 `zerodep` 门禁。
- 实验：真实 PyTorch 2.11.0+cu128 在 `rbh101` 上用 `size` 和 `static`
  profile 于 H100 运行。被审计的 `lean` 构建因移除 docstring 导致 torch 导入
  失败；恢复 docstring 的隔离重建通过。该 `lean` 修复已进入本地 `main`
  工作树。`static-lean` 仍移除 docstring，其 torch 支持未测试。
- 进行中：CPython 实验性 JIT 未在任何 SnugPy profile 中启用。

准确范围和日志见[验证证据](reference/verification.md)。
