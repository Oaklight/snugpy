# Docker 与沙盒

SnugPy 运行时镜像发布在
[`oaklight/snugpy`](https://hub.docker.com/r/oaklight/snugpy)，只支持 `linux/amd64`。

## 标签

| 标签 | 发行变体 | 基础镜像 | Shell | pip |
| --- | --- | --- | --- | --- |
| `0.1.0`、`latest` | `runtime-nano` | `scratch` | 无 | 无 |
| `0.1.0-runtime` | `runtime` | `scratch` | 无 | 无 |
| `0.1.0-distroless` | `runtime` | distroless `cc-debian12` | 无 | 无 |
| `0.1.0-debian` | `runtime` | Debian 12 slim | 有 | 无 |

`runtime` 保留预装 `site-packages` 和预编译字节码。`runtime-nano` 删除预编译字节码，
镜像更小，但首次导入模块时要编译。scratch 镜像以 UID 65532 运行，不包含 shell 或包
管理器。

## 运行

```bash
docker run --rm --entrypoint python3.14 oaklight/snugpy:0.1.0 \
  -c 'import ssl, sqlite3; print("runtime-ok")'

docker run --rm --entrypoint python3.14 oaklight/snugpy:0.1.0-debian \
  -c 'import ssl, sqlite3; print("runtime-ok")'
```

## 镜像体积

| 镜像 | 发行变体 | 最终字节 | MiB | Shell | 包管理器 |
| --- | --- | ---: | ---: | --- | --- |
| Debian slim | `runtime` | 131,471,769 | 125.38 | 有 | apt |
| Distroless | `runtime` | 75,338,025 | 71.85 | 无 | 无 |
| Scratch | `runtime` | 65,259,602 | 62.24 | 无 | 无 |
| Scratch | `runtime-nano` | 33,500,721 | 31.95 | 无 | 无 |

Scratch 根文件系统为 16,255,634 字节，只包含所需库、加载器、CA 证书、tzdata、NSS
文件和运行时目录。其余体积由安装的 Python 树决定。

## 本地构建

```bash
./scripts/publish-images.sh 3.14 static-lean linux-x86_64 \
  --namespace oaklight --tag 0.1.0
```

添加 `--push --latest` 发布。脚本构建所有镜像，运行模块和 SQLite 烟测，只有烟测
通过后才推送。

## Agent 沙盒模式

Agent 沙盒可以从运行时变体构建派生镜像，在镜像构建阶段安装第三方包。运行时变体
删除 pip，因此不要在容器运行时执行 `pip install`。

```dockerfile
FROM oaklight/snugpy:0.1.0-runtime
COPY app/ /app/
USER 65532
ENTRYPOINT ["python3.14", "/app/main.py"]
```

需要 numpy 或 pandas 时，在 builder 阶段使用完整 CPython 安装，然后把生成的
`site-packages` 复制到 `runtime` 镜像。发布前验证 wheel ABI 与 CPython 3.14 匹配。

## 限制

- 发布工作流只发布 `linux/amd64` 镜像，不发布多架构 manifest。
- scratch 镜像没有 shell、包管理器或用户态工具。
- 归档和镜像不捆绑外部 C 库。scratch 镜像包含固定 soname 和 CA 文件。
- `static-lean` 是非 PIE。容器或 VM 是安全边界。
