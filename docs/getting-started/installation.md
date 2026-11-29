# 安装

需要区分两个安装对象：

- `snugpy` CLI：用于构建和测量 CPython 发行版。
- SnugPy 运行时：CPython 发行归档或 Docker 镜像。

PyPI 上的 `snugpy` 包是 CLI，不是解释器运行时。

## 安装 CLI

### 一行安装器

安装器要求 Python 3.10 或更新版本。它会在
`${XDG_DATA_HOME:-$HOME/.local/share}/snugpy` 创建隔离虚拟环境，并在
`${XDG_BIN_HOME:-$HOME/.local/bin}/snugpy` 创建 CLI 链接。

```bash
curl -fsSL https://raw.githubusercontent.com/Oaklight/snugpy/main/install.sh | bash
snugpy --version
```

固定 PyPI 版本：

```bash
curl -fsSL https://raw.githubusercontent.com/Oaklight/snugpy/main/install.sh |
  SNUGPY_VERSION=0.1.0 bash
```

安装器不会复用没有标记的非空目录，也不会覆盖无关的 `snugpy` 可执行文件。设置
`SNUGPY_FORCE=1` 可以覆盖可执行文件冲突。设置 `SNUGPY_PYTHON` 可以选择创建虚拟环境
所用的 Python。

### pip

```bash
python -m pip install snugpy
```

### conda

0.1.0 没有 conda 运行时包。在已激活的 conda 环境中安装 CLI：

```bash
conda activate myenv
python -m pip install snugpy
```

一行安装器会检测 `CONDA_PREFIX`，但不会修改当前 conda 环境。希望 `snugpy` 在所有
conda 环境之外可用时使用安装器；希望它属于某个 conda 环境时使用
`python -m pip install snugpy`。

运行时包的设计和限制见 [Conda](../guides/conda.md)。

## 安装运行时

运行时归档位于 GitHub Releases。归档包含一个顶层 `snugpy-*` 目录。

```bash
mkdir -p "$HOME/.local/opt"
tar -xJf snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz \
  -C "$HOME/.local/opt"
"$HOME/.local/opt/snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano/bin/python3.14" \
  -c 'import ssl, sqlite3; print("runtime-ok")'
```

运行时变体不包含 pip、`ensurepip`、头文件或构建工具。请在镜像或归档构建阶段安装
Python 包。需要 pip 和 `venv` 时使用 `headless` 发行变体。

## Docker

发布镜像只支持 `linux/amd64`。

| 标签 | 发行变体 | 基础镜像 | Shell | pip |
| --- | --- | --- | --- | --- |
| `0.1.0`、`latest` | `runtime-nano` | `scratch` | 无 | 无 |
| `0.1.0-runtime` | `runtime` | `scratch` | 无 | 无 |
| `0.1.0-distroless` | `runtime` | distroless `cc-debian12` | 无 | 无 |
| `0.1.0-debian` | `runtime` | Debian 12 slim | 有 | 无 |

```bash
docker run --rm --entrypoint python3.14 oaklight/snugpy:0.1.0 \
  -c 'import ssl, sqlite3; print("runtime-ok")'

docker run --rm --entrypoint python3.14 oaklight/snugpy:0.1.0-debian \
  -c 'import ssl, sqlite3; print("runtime-ok")'
```

## 验证安装

```bash
snugpy --version
snugpy list
```

运行时归档：

```bash
./bin/python3.14 -VV
./bin/python3.14 -c 'import sys; print(sys.prefix)'
```

## 卸载

```bash
curl -fsSL https://raw.githubusercontent.com/Oaklight/snugpy/main/uninstall.sh | bash
```

自定义前缀或可执行目录时，安装和卸载要传入相同值：

```bash
curl -fsSL https://raw.githubusercontent.com/Oaklight/snugpy/main/uninstall.sh |
  SNUGPY_PREFIX="$HOME/.local/share/snugpy" \
  SNUGPY_BIN_DIR="$HOME/.local/bin" bash
```

卸载器只删除带有有效 `.snugpy-install` 标记的虚拟环境，以及指向该环境的符号链接。
它不会删除没有标记的目录。conda 环境中的 pip 安装用
`python -m pip uninstall snugpy` 删除。
