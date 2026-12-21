# 快速开始

## 使用 CLI

```bash
snugpy --version
snugpy list
snugpy paths 3.14 static-lean linux-x86_64
```

`snugpy list` 打印已配置的版本、目标、profile 和发行变体。`snugpy paths`
打印一个构建单元的源码、工作目录、构建目录、前缀、结果和归档路径。

## 运行运行时归档

```bash
tar -xJf snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz
cd snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano
./bin/python3.14 -c 'import ssl, sqlite3, json; print("runtime-ok")'
```

`runtime-nano` 移除了 `__pycache__`。标准库模块首次导入时会编译。启动延迟
优先于镜像体积时使用 `runtime`。

## 运行 Docker 镜像

```bash
docker run --rm --entrypoint python3.14 oaklight/snugpy:0.1.0 \
  -c 'import ssl, sqlite3; print("runtime-ok")'
```

默认镜像没有 shell。开发时需要 shell 或 apt，使用
`oaklight/snugpy:0.1.0-debian`。

## 创建虚拟环境

只有 `headless`、`headed` 和 `test` 保留 `venv` 和 `ensurepip`。运行时变体
不保留。使用 `headless` 归档：

```bash
./bin/python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install six
```

完整变体矩阵和原生扩展要求见 [pip 与 venv](../guides/pip-venv.md)。

## 构建一个发行变体

源码构建需要 conda 工具链。参见[从源码构建](../guides/build.md)。

```bash
./scripts/setup-conda.sh "$HOME/ml_lab/envs/snugpy"
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate "$HOME/ml_lab/envs/snugpy"

./scripts/fetch.sh 3.14 --zerodep
./scripts/build.sh 3.14 static-lean linux-x86_64 --jobs "$(nproc)"
./scripts/test.sh 3.14 static-lean linux-x86_64 --smoke
./scripts/package.sh 3.14 static-lean linux-x86_64 --distribution runtime-nano
```

归档写入 `dist/`。省略 `--distribution` 时，打包器构建全部七个已配置变体。
