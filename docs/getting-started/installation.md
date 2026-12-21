# 安装

需要区分两种安装：

- `snugpy` CLI：构建和测量 CPython 发行版。
- SnugPy 运行时：CPython 发行归档或 Docker 镜像。

PyPI 上的 `snugpy` 包是 CLI，不是解释器运行时。

## 安装 CLI

### 一行安装脚本

安装脚本需要 Python 3.10 或更新版本。它在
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

选择其他前缀或可执行文件目录：

```bash
curl -fsSL https://raw.githubusercontent.com/Oaklight/snugpy/main/install.sh |
  SNUGPY_PREFIX="$HOME/.local/share/snugpy" \
  SNUGPY_BIN_DIR="$HOME/.local/bin" bash
```

安装脚本拒绝复用没有标记的非空目录，也拒绝替换无关的 `snugpy` 可执行文件。
可执行文件冲突时设置 `SNUGPY_FORCE=1`。用 `SNUGPY_PYTHON` 选择创建虚拟环境
的 Python。重新运行同一命令可更新受管虚拟环境。

安装后的 CLI 读取 wheel 内置配置，并把构建输出写到当前目录。在源码检出中运行
时，使用该检出的 `configs/`。

### pip

```bash
python -m pip install snugpy
```

### conda

0.1.0 没有 conda 运行时包。要把 CLI 装进当前 conda 环境，使用该环境的 pip：

```bash
conda activate myenv
python -m pip install snugpy
```

一行安装脚本会检测 `CONDA_PREFIX`、报告它，并且不修改 conda 环境。运行时包
设计和当前限制见 [Conda](../guides/conda.md)。

## 安装运行时

运行时归档附在 GitHub Releases。归档包含一个顶层 `snugpy-*` 目录。

```bash
mkdir -p "$HOME/.local/opt"
tar -xJf snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz \
  -C "$HOME/.local/opt"
"$HOME/.local/opt/snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano/bin/python3.14" \
  -c 'import ssl, sqlite3; print("runtime-ok")'
```

运行时变体不包含 pip、`ensurepip`、头文件或构建工具。请在镜像或归档构建阶段
安装 Python 包；需要 pip 和 `venv` 时使用 `headless`。

## Docker

已发布镜像仅支持 `linux/amd64`。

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
snugpy paths 3.14 static-lean linux-x86_64
```

对于运行时归档：

```bash
./bin/python3.14 -VV
./bin/python3.14 -c 'import sys; print(sys.prefix)'
```

## 卸载

```bash
curl -fsSL https://raw.githubusercontent.com/Oaklight/snugpy/main/uninstall.sh | bash
```

自定义前缀或可执行文件目录时，安装和卸载脚本都传相同值：

```bash
curl -fsSL https://raw.githubusercontent.com/Oaklight/snugpy/main/uninstall.sh |
  SNUGPY_PREFIX="$HOME/.local/share/snugpy" \
  SNUGPY_BIN_DIR="$HOME/.local/bin" bash
```

卸载脚本只删除带有有效 `.snugpy-install` 标记、且链接指向该虚拟环境的安装。
它不删除无标记目录。conda 环境中的 pip 安装用
`python -m pip uninstall snugpy` 删除。
