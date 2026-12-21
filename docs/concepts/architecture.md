# 架构

SnugPy 是一个驱动 CPython 构建的 Python 包。`snugpy` 命令解析配置、构建独立
构建单元、执行验证、打包并测量。运行时归档包含 CPython，不包含 SnugPy 工具链。

## 流水线

```text
configs/*.toml
      |
      v
Config.resolve(version, profile, target) -> BuildSpec
      |
      v
source.verify -> 复制到 work/ -> configure/PCbuild -> make -> 安装到 out/
      |
      v
validate: 烟测 + ABI + zerodep（完整模式还运行 CPython 回归）
      |
      v
package: 复制前缀 -> strip -> 生成 dist/ 中的各发行变体归档
      |
      v
measure: 体积、外部库、启动时间、RSS、工作负载
      |
      v
report: results/summary.csv 和 results/report.md
```

构建单元是 `(version, profile, target)` 三元组。每个单元有独立的源码、工作
目录、安装前缀、结果和归档路径，因此一个 profile 不会覆盖另一个。

## 模块

| 模块 | 职责 |
| --- | --- |
| `snugpy_build/cli.py` | `argparse` 命令和退出码 |
| `snugpy_build/config.py` | 加载并校验五个 TOML 文件，解析 `BuildSpec` |
| `snugpy_build/profiles.py` | 编译器、configure、链接参数和环境构造 |
| `snugpy_build/distributions.py` | 发行变体排除规则和烟测导入 |
| `snugpy_build/source.py` | 下载 CPython 和 zerodep，校验 SHA-256/commit，安全解压 |
| `snugpy_build/build.py` | 隔离的 configure 或 MSVC `PCbuild` 构建、安装、rpath 设置 |
| `snugpy_build/validate.py` | 烟测、C 扩展 ABI、zerodep、完整回归 |
| `snugpy_build/package.py` | strip 暂存树、确定性归档、解压后烟测 |
| `snugpy_build/metrics.py` | 体积、外部库、启动、RSS、工作负载测量 |
| `snugpy_build/report.py` | 汇总各单元元数据，生成矩阵报告 |
| `snugpy_build/paths.py` | 单个构建单元的规范路径 |
| `snugpy_build/resources.py` | 在 wheel 或源码检出中定位配置 |

## 配置

| 文件 | 内容 |
| --- | --- |
| `configs/versions.toml` | CPython 版本、tag、URL、SHA-256、Git commit、源码目录；zerodep 固定版本 |
| `configs/targets.toml` | 平台、架构、runner、容器、构建后端、apt 包 |
| `configs/profiles.toml` | 编译器、configure 参数、C/C++/链接参数、外部库模式 |
| `configs/distributions.toml` | 默认变体、各变体排除规则、烟测导入 |
| `configs/release-selection.toml` | 按版本和目标记录评审后的发布批准 |

加载器会拒绝格式错误的固定版本、未知平台或后端、发行排除规则中的路径穿越、
以及缺失的默认发行变体。CPython 版本可以写成 `3.14`、`3.14.9` 或 `v3.14.9`。

wheel 把 TOML 文件安装到 `share/snugpy/configs`。在源码检出之外运行时，CLI
使用 wheel 内置配置，并把输出写到当前目录。当前目录存在
`configs/versions.toml` 时，CLI 使用该检出的配置。

## 构建后端

`configure` 目标运行 CPython 的 `configure`、`make` 和 `make install`。
`windows-x86_64` 使用 `PCbuild/build.bat` 和 `PC/layout`，通过 MSVC 构建。
两条路径使用同一个 `BuildSpec`。

对 ELF 安装，构建过程把 `RUNPATH` 设为 `$ORIGIN/../lib`。共享 libpython 的
profile 因此能相对于前缀找到 `libpython3.14.so.1.0`。较小的 `libpython3.so`
只是链接器名称，不是运行时库。

## 验证模型

烟测模式运行运行时检查和 ABI 门禁。完整模式还运行 CPython 回归测试和固定的
`zerodep` 测试。只有完整模式且没有门禁失败或跳过时，`eligible` 才为 true。
发布工作流要求已批准单元的 `eligible: true`。

## 打包模型

打包器复制一次前缀，strip 暂存副本，再从同一棵树生成所选变体。排除规则按路径
分量匹配；匹配到目录时，该目录下的所有文件都会被排除。Windows 的 `Lib`、
`DLLs` 和 `Scripts` 路径会先映射到 POSIX 布局再匹配。

在暂存树和压缩器相同的条件下，归档是确定性的。归档包含一个顶层目录，以及
CPython PSF 许可证和第三方许可证清单。每个归档都会解压到临时目录并做烟测，
然后才记录元数据。

参见[运行时模型](runtime-model.md)了解 profile 和发行变体，参见
[验证证据](../reference/verification.md)了解测量结果。
