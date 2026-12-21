# 兼容性

SnugPy 保留 CPython 实现。它不重新实现语言，也不重新实现 C 扩展 ABI。

## 保持兼容的部分

| 接口 | 行为 |
| --- | --- |
| 语言语义 | CPython 3.14.9 |
| 标准库 | CPython 标准库，减去发行变体删除的文件 |
| C 扩展 ABI | CPython 3.14 ABI |
| `sys.implementation.name` | `cpython` |
| Wheel 标签 | CPython 3.14 使用 `cp314` |
| `python -m venv` | `headless`、`headed`、`test` 可用 |
| `python -m pip` | `headless`、`headed`、`test` 可用 |

运行时发行变体可以删除 pip、venv、头文件和构建工具。这不改变解释器 ABI，只
改变前缀能做什么。

## 两个版本轴

SnugPy 有产品版本和运行时版本：

- 产品版本：`snugpy 0.1.0`，构建和打包工具链。
- 运行时版本：CPython `3.14.9`，归档中的解释器。

运行时通过 `sys.version_info`、`sys.version` 和 `sys.implementation` 报告真实
CPython 版本。产品版本属于 CLI、产物名称、Docker 标签和包元数据。不要把
`sys.version_info` 替换成产品版本。

产物名称保留两者：

```text
snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz
```

## 平台支持

| 目标 | 状态 | 验证范围 |
| --- | --- | --- |
| `linux-x86_64` | 已批准发布 | `static-lean` 完整 CPython 回归和 zerodep 测试 |
| `linux-arm64` | CI 已验证 | 原生 ARM64 构建、烟测、ABI 检查和打包 |
| `macos-arm64` | CI 已验证 | 原生 Apple Silicon 构建和打包 |
| `macos-x86_64` | CI 已验证 | 原生 Intel 构建和打包 |
| `windows-x86_64` | CI 已验证 | MSVC `PCbuild` 和 `PC/layout`，`tar.xz` 布局 |

`CI 已验证`表示原生工作流完成构建、烟测、打包和测量，不代表产物已批准发布。

macOS 归档目前按绝对路径链接 Homebrew 库。在加入依赖打包前，它们只是 runner
兼容的 CI 产物。Windows 产物是 `tar.xz` 布局，不是 `.exe` 安装器。

## 发行层面的兼容性

删除文件不改变 ABI，但可能破坏依赖这些文件的包：

- `static-lean` 设置 `--without-doc-strings`。Torch 2.11 在这类构建上导入
  失败，因为 `torch.distributed.rpc` 断言 docstring 存在。被审计的 `lean`
  构建也有该选项并失败。恢复 docstring 的 `lean` 构建通过了同一检查，该配置
  已进入本地 `main` 工作树。参见
  [H100 上的 PyTorch](../guides/torch-h100.md)。
- `runtime-nano` 移除预编译字节码。包仍能导入，但首次导入会编译源文件。
- `runtime` 和 `runtime-nano` 保留 `site-packages`，镜像构建时安装的原生包会
  保留。其原生依赖也必须存在。

## 与更小解释器对比

| 运行时 | 实现方式 | 兼容性 | 主要取舍 |
| --- | --- | --- | --- |
| CPython 3.14.9 完整 `test` 构建 | 参考实现 | 完整语言、标准库和 C 扩展 ABI | 体积最大 |
| SnugPy 0.1.0 | CPython 3.14.9，裁剪并优化 | 完整语言和 C 扩展 ABI；变体删除文件 | 发布目标为 Linux x86_64；运行时变体无 pip |
| MicroPython 1.29.0 | 独立 C 实现 | Python 3.4 语法及部分后续特性；标准库子集 | 不是完整 CPython；无 CPython C 扩展 ABI |
| PocketPy 2.2.0 | 独立 C11 实现 | Python 3 子集 | 面向游戏脚本；不是完整 CPython |
| Monty 1.7.0 | 独立 Rust 实现 | 部分 Python 3.14 子集，带沙箱 API | 无默认文件系统和网络；能力由宿主提供 |

程序需要完整 CPython 兼容性和 CPython wheel/扩展时，选择 SnugPy。语言子集足够
时，MicroPython 和 PocketPy 更合适。宿主需要控制每个能力，并且程序能运行在
沙箱 API 中时，Monty 更合适。

## 限制

- SnugPy 不是安全沙盒。使用容器或 VM。
- `static-lean` 是非 PIE。
- 归档不捆绑外部 C 库。
- macOS 归档引用 Homebrew dylib。
- Windows 产物不是安装器。
- `runtime` 和 `runtime-nano` 不包含 pip 或 `ensurepip`。
- `runtime-nano` 首次导入时编译模块。
- `static-lean` 移除 docstring；该 profile 的 torch 兼容性未验证。修复后
  `lean` 的 torch 结果来自隔离重建。
