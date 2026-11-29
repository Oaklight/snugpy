# 从源码构建

## 工具链

构建工具链是 conda-forge 环境，包含 Python 3.12、GCC 16、Clang 23、`lld`、
binutils、`patchelf`、`hyperfine`、GNU `time`、ShellCheck、`go-shfmt`，以及
CPython 可选扩展需要的库。

```bash
git clone git@github.com:Oaklight/snugpy.git
cd snugpy

./scripts/setup-conda.sh "$HOME/ml_lab/envs/snugpy"

source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate "$HOME/ml_lab/envs/snugpy"
```

新前缀优先使用 `conda-linux-64.lock`。锁文件不存在时回退到 `environment.yml`；已有
前缀从 `environment.yml` 更新。设置 `SNUGPY_CONDA_USE_LOCK=0` 可以强制使用 YAML。

不激活环境、直接使用时（CI 采用这种方式）：

```bash
export SNUGPY_CONDA_PREFIX="$HOME/ml_lab/envs/snugpy"
export PATH="$SNUGPY_CONDA_PREFIX/bin:$PATH"
```

`SNUGPY_CONDA_PREFIX` 优先于 `CONDA_PREFIX`。conda 激活会导出优化和加固后的
`CFLAGS`、`CPPFLAGS` 和 `LDFLAGS`；SnugPy 丢弃这些值，只提供所选 profile 的标志
以及 conda 的 include 和 library 路径。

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

一个构建单元由版本、profile 和目标组成。每个单元有独立源码树、构建目录、安装前缀、
日志和结果目录。

## 选择 profile

| Profile | 用途 |
| --- | --- |
| `baseline` | 参考构建 |
| `size` | GCC 体积优化 |
| `lto` | GCC 体积优化加 LTO |
| `static` | 静态链接 libpython |
| `clang-oz` | Clang 体积实验 |
| `lean` | Clang 体积优化，删除 docstring 和 section |
| `static-lean` | 发布部署 profile |

运行全部七个 profile：

```bash
make matrix
```

矩阵命令不会因为无关失败而停止。使用每个单元的结果前先检查结果。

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

macOS 需要 Apple SDK 和原生签名工具。Windows 使用 MSVC `PCbuild`。两者都不是本项目
支持的 Docker 构建目标。

## 门槛

Profile 只有通过这些检查才能成为发布候选：

- CPython 回归测试
- 固定 `zerodep` 测试，需要网络
- ABI 门槛
- 标准库清单检查
- 每个所选发行变体的烟测
- 体积、启动和 RSS 测量

烟测不足以发布。当前测量结果见[打包产物](package.md)和
[版本矩阵](../reference/version-matrix.md)。
