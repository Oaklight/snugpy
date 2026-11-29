# Conda

## 当前状态

SnugPy 0.1.0 不发布 conda 运行时包。当前支持的 conda 用法是在已激活环境中安装构建
和测量 CLI：

```bash
conda create -n snugpy -c conda-forge python=3.14 pip
conda activate snugpy
python -m pip install snugpy
snugpy --version
```

这只把 CLI 安装到 conda 环境，不替换环境的 Python。运行时仍来自归档或 Docker 镜像。

## 为什么 `conda install snugpy` 不会替换 Python

Conda 按包名解析依赖。名为 `snugpy` 的包即使安装 `bin/python`，也不满足对 `python`
的依赖。已编译的 conda 包依赖 `python`、`python_abi`，有时还依赖 `libpython`。只
替换 `$CONDA_PREFIX/bin/python` 而不提供这些元数据和 ABI 部件，会破坏环境。

有两种可能的 conda 运行时设计。

### 方案 A：专用环境

`snugpy` 包把完整运行时安装到 `$CONDA_PREFIX`：

```text
$CONDA_PREFIX/bin/python
$CONDA_PREFIX/bin/python3
$CONDA_PREFIX/bin/python3.14
$CONDA_PREFIX/bin/pip
$CONDA_PREFIX/lib/libpython3.14.so.1.0
$CONDA_PREFIX/lib/python3.14/
$CONDA_PREFIX/include/python3.14/
```

然后可以使用：

```bash
conda create -n app -c oaklight snugpy
conda activate app
python -V
python -m pip -V
```

Conda 仍不知道 `snugpy` 提供 Python。不要在这个环境执行 `conda install numpy`；它会
尝试安装 conda-forge 的 `python` 包并与 SnugPy 冲突。请使用 `python -m pip`。

这个方案需要共享 libpython 的 profile、pip、`ensurepip`、头文件和
`python3.14-config`。它适合由 pip 管理的专用环境。

### 方案 B：conda 原生 Python 包

构建一个名字就是 `python` 的 conda 包：

```text
python 3.14.9 snugpy_0
```

再添加一个小的 `snugpy` 元包，依赖这个精确构建。这样 `conda install snugpy` 会把
SnugPy 的 Python 安装成环境的 Python 包，依赖求解器也能识别。还需要 `python_abi`、
`libpython`、pip 和头文件元数据，并用 conda-forge 包做 ABI 测试。

conda-forge 不会接受替换 `python` 的包。这个方案必须发布到项目自有频道，例如
`oaklight`。

## 建议

Agent 沙盒使用 Docker 或归档。Conda 原生 CLI 目前使用
`python -m pip install snugpy`。需要 conda 运行时且能接受 pip 管理包时，先做方案 A。
只有必须在同一环境用 `conda install` 管理依赖 Python 的二进制包时，才做方案 B。

## 卸载

```bash
python -m pip uninstall snugpy
```
