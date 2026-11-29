# 版本策略

## 产品版本和运行时版本

SnugPy 保持两个版本轴独立：

- 产品版本：构建、打包和 CLI 工具链。使用 SemVer，从 `0.1.0` 开始。
- 运行时版本：归档中的 CPython 版本。当前为 `3.14.9`。

运行时必须通过 `sys.version_info`、`sys.version` 和 `sys.implementation` 报告真实
CPython 版本。产品版本属于 CLI、产物名称、包元数据和容器标签。

## 产物命名

```text
snugpy-<product>-cpython<python>-<target>-<profile>-<distribution>.tar.xz
```

示例：

```text
snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz
```

Docker 标签跟随产品发布，并用后缀表示镜像类型：

```text
oaklight/snugpy:0.1.0
oaklight/snugpy:0.1.0-runtime
oaklight/snugpy:0.1.0-distroless
oaklight/snugpy:0.1.0-debian
```

## Python 版本策略

SnugPy 工具链和 `zerodep` 的兼容下限是 Python 3.10。这不是发行声明。CPython 每个次
版本有不同 ABI。初始目标是一个固定的 CPython 3.14 维护版本。

未来版本作为独立固定源码、构建矩阵、ABI 检查和发布决定添加。编译对象、前缀和配置
不在次版本之间共享。

## Conda 包版本

如果 SnugPy 发布 conda 运行时包，包版本应跟随运行时版本，例如 `snugpy 3.14.9`。
产品版本可以编码在 build string 中。这样 `conda install snugpy=3.14` 才有明确含义。
PyPI CLI 包仍使用产品版本。

只安装 CLI 的 conda 包应使用产品版本，并在环境内通过 `python -m pip` 安装。它不能
声称提供环境的 `python` 包。
