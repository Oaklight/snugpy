# 从源码构建

## 工具链

构建工具链是 conda-forge 环境。它包含 Python 3.12、GCC 16、Clang 23、`lld`、
binutils、`patchelf`、`hyperfine`、GNU `time`、ShellCheck、`go-shfmt`，以及
CPython 可选扩展所需的库。

```bash
git clone git@github.com:Oaklight/snugpy.git
cd snugpy

./scripts/setup-conda.sh "$HOME/ml_lab/envs/snugpy"

source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate "$HOME/ml_lab/envs/snugpy"
```

`scripts/setup-conda.sh` 对新前缀优先使用 `conda-linux-64.lock`。它回退到
`environment.yml`，并用 `environment.yml` 更新已有前缀。设置
`SNUGPY_CONDA_USE_LOCK=0` 强制使用 YAML 路径。该 lock 仅限 Linux x86-64。

不激活环境直接使用，这也是 CI 的方式：

```bash
export SNUGPY_CONDA_PREFIX="$HOME/ml_lab/envs/snugpy"
export PATH="$SNUGPY_CONDA_PREFIX/bin:$PATH"
```

`SNUGPY_CONDA_PREFIX` 优先于 `CONDA_PREFIX`。Conda 激活会导出优化和加固的
`CFLAGS`、`CPPFLAGS`、`LDFLAGS`；SnugPy 丢弃这些值，只提供所选 profile 的
参数和必需的 include/library 路径。这使 `baseline` 和体积 profile 可比较。

## 构建一个单元

```bash
./scripts/check-deps.sh
./scripts/fetch.sh 3.14 --zerodep
./scripts/build.sh 3.14 static-lean linux-x86_64 --jobs "$(nproc)"
./scripts/test.sh 3.14 static-lean linux-x86_64 --smoke
./scripts/package.sh 3.14 static-lean linux-x86_64
./scripts/measure.sh 3.14 static-lean linux-x86_64 --runs 10
./scripts/report.sh
```

构建单元是版本、profile 和目标的三元组。每个单元有独立的源码树、构建目录、
安装前缀、日志和结果目录。

常用 CLI 形式：

```bash
python -m snugpy_build.cli build 3.14 static-lean linux-x86_64 --dry-run
python -m snugpy_build.cli build 3.14 static-lean linux-x86_64 --no-clean
python -m snugpy_build.cli test 3.14 static-lean linux-x86_64 --full --network
python -m snugpy_build.cli test 3.14 static-lean linux-x86_64 --smoke --no-zerodep
python -m snugpy_build.cli measure 3.14 static-lean linux-x86_64 --skip-perf
```

`--dry-run` 打印解析后的源码、工作目录、前缀、configure 命令、环境、构建命令
和安装命令，不执行构建。

## 选择 profile

| Profile | 编译器 / 链接 | 用途 |
| --- | --- | --- |
| `baseline` | GCC，共享 libpython | 参考构建 |
| `size` | GCC `-Os`，共享 libpython | GCC 体积优化 |
| `lto` | GCC `-Os`、`--with-lto` | 体积加 LTO |
| `static` | GCC `-Os`，静态 libpython | 静态 libpython 实验 |
| `clang-oz` | Clang `-Oz`，共享 libpython | Clang 体积实验 |
| `lean` | Clang `-Oz`，section GC | 共享体积实验；当前 `main` 已恢复 docstring |
| `static-lean` | Clang `-Oz`，静态 libpython，非 PIE，安全 ICF，Debian 12 | 发布部署 profile |
| `macos-static` | Clang `-Os`，静态 libpython | macOS 原生 CI |
| `windows-release` | MSVC `PCbuild` | Windows 原生 CI |

前七个 profile 构成 Linux 对比矩阵。`macos-static` 和 `windows-release` 是
目标专用 profile。运行 Linux 矩阵：

```bash
make matrix
```

矩阵命令不会因无关失败而停止。它把构建任务数上限设为 32。使用前检查每个
单元的结果。

## 原生目标

| 目标 | Runner | Profile | 后端 |
| --- | --- | --- | --- |
| `linux-x86_64` | `ubuntu-24.04` / Debian 12 容器 | `static-lean` | `configure` |
| `linux-arm64` | `ubuntu-24.04-arm` / Debian 12 容器 | `static-lean` | `configure` |
| `macos-arm64` | `macos-15` | `macos-static` | `configure` |
| `macos-x86_64` | `macos-15-intel` | `macos-static` | `configure` |
| `windows-x86_64` | `windows-2025` | `windows-release` | `pcbuild` |

```bash
./scripts/build.sh 3.14 static-lean linux-arm64 --jobs "$(nproc)"
./scripts/build.sh 3.14 macos-static macos-arm64 --jobs "$(sysctl -n hw.logicalcpu)"
python -m snugpy_build.cli build 3.14 windows-release windows-x86_64
```

macOS 需要 Apple SDK 和原生代码签名工具。Windows 使用 MSVC `PCbuild`。两者
都不是本项目支持的 Docker 构建目标。

## 门禁

只有完整模式且没有门禁失败或跳过时，`eligible` 才为 true。完整模式门禁包括：

- 版本和 sysconfig 检查
- `ensurepip`、venv 创建和 venv 解释器
- 运行时烟测套件
- C 扩展 ABI 编译和导入
- 固定 `zerodep` 的编译、导入和测试
- CPython 回归测试套件

烟测不足以发布。发布工作流还会打包所有发行变体、运行 `check-abi.sh` 并记录
测量，但这些步骤不参与 `eligible` 计算。

当前代码没有标准库清单门禁。`metrics.py` 把 `extension_inventory_diff` 写为
null。不要把清单 diff 当作发布证据。

当前证据见[验证证据](../reference/verification.md)，测量结果见
[基准测试](../guides/benchmarks.md)。
