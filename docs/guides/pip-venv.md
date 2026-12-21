# pip 与 venv

发行变体决定 pip 和 venv 是否存在。解释器 ABI 不变。

## 可用性

| 发行变体 | `python -m pip` | `python -m venv` | 头文件 / `python3.14-config` | 典型用途 |
| --- | --- | --- | --- | --- |
| `headless` | 有 | 有 | 有 | 通用运行时和构建宿主 |
| `headed` | 有 | 有 | 有 | 桌面/Tk 运行时 |
| `test` | 有 | 有 | 有 | 完整兼容性测试 |
| `micro` | 无 | 无 | 无 | 仅标准库沙盒 |
| `nano` | 无 | 无 | 无 | 最小仅标准库沙盒 |
| `runtime` | 无 | 无 | 无 | 带预装包的沙盒 |
| `runtime-nano` | 无 | 无 | 无 | 最小带预装包沙盒 |

`headless`、`headed` 和 `test` 保留 `ensurepip`、`site-packages`、`venv`、
头文件和 `config-*` 目录。`runtime` 保留 `site-packages`，但移除 pip、
setuptools、`ensurepip`、`venv`、头文件和构建文件。`runtime-nano` 还移除
`__pycache__`。

## 用 `headless` 创建 venv

```bash
tar -xJf snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-headless.tar.xz
cd snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-headless
./bin/python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install six
python -c 'import ssl, sqlite3, ctypes; print("venv-ok")'
```

`python -m venv` 通过 `ensurepip` 使用解释器内置的 pip。venv 有自己的
`site-packages`，不会修改解压出来的前缀。

远端 `size` 和 `static` 检查创建了 venv，导入了 `ssl`、`sqlite3` 和
`ctypes`，并从本地 wheelhouse 安装包。`size` 的 headless 归档解压后也通过了
venv 检查。参见[验证证据](../reference/verification.md)。

## 在运行时镜像中安装包

`runtime` 和 `runtime-nano` 没有安装器。请在镜像构建阶段使用带 pip 的构建器
安装包，再把生成的 `site-packages` 复制进运行时镜像。包必须面向 CPython 3.14
和 `cp314` ABI，其原生依赖也必须存在于运行时镜像中。

```dockerfile
FROM python:3.14-slim AS builder
RUN pip install --target /packages numpy pandas

FROM oaklight/snugpy:0.1.0-runtime
COPY --from=builder /packages/ /opt/snugpy/lib/python3.14/site-packages/
COPY app/ /app/
USER 65532
ENTRYPOINT ["python3.14", "/app/main.py"]
```

SnugPy 项目在一次单独的本地检查中验证了 scratch 镜像里的 numpy 2.5.5 和
pandas 3.1.1。该检查不是 CI 门禁，镜像本身不包含这些包。

## 原生扩展

扩展必须匹配 CPython 3.14 ABI。使用目标解释器的头文件从源码构建，或安装
`cp314` wheel。`headless`、`headed` 和 `test` 包含源码构建所需的头文件和
`python3.14-config`。运行时变体不包含。

扩展使用的外部 C 库也必须存在。SnugPy 归档不捆绑这些库。参见
[运行时外部库](../reference/runtime-libraries.md)。

## venv 的 TLS 注意事项

venv 继承基础解释器的 OpenSSL 路径。在缺少构建环境 CA 路径的宿主上，运行
Python 前设置：

```bash
export SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
```

scratch 镜像已经设置了这个变量。

## Torch

PyTorch 不是任何发行变体的一部分。H100 实验把 `torch-2.11.0+cu128` cp314
wheel 安装到 `headless` 风格前缀和 venv 中。结果，包括 `lean` 的 docstring
失败和已进入本地 `main` 工作树的修复，见 [H100 上的 PyTorch](torch-h100.md)。
