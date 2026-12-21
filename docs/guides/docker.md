# Docker 与沙盒

SnugPy 运行时镜像发布在
[`oaklight/snugpy`](https://hub.docker.com/r/oaklight/snugpy)。仅支持
`linux/amd64`。

## 标签

| 标签 | 发行变体 | 基础镜像 | Shell | pip |
| --- | --- | --- | --- | --- |
| `0.1.0`、`latest` | `runtime-nano` | `scratch` | 无 | 无 |
| `0.1.0-runtime` | `runtime` | `scratch` | 无 | 无 |
| `0.1.0-distroless` | `runtime` | distroless `cc-debian12` | 无 | 无 |
| `0.1.0-debian` | `runtime` | Debian 12 slim | 有 | 无 |

`runtime` 保留预装 `site-packages` 和预编译字节码。`runtime-nano` 移除预编译
字节码，因此体积更小，但首次导入时编译模块。scratch 和 distroless 镜像以
UID 65532 运行，没有 shell 或包管理器。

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

scratch 根文件系统为 16,255,634 字节。它只包含必需库、加载器、CA 证书、
tzdata、NSS 文件和运行时目录。其余体积由已安装 Python 树决定。

## 本地构建

```bash
./scripts/publish-images.sh 3.14 static-lean linux-x86_64 \
  --namespace oaklight --tag 0.1.0
```

加 `--push --latest` 发布。脚本构建所有镜像，运行模块和 SQLite 烟测，只在
测试通过后推送。发布工作流通过仓库密钥提供 Docker Hub 凭据。

## Agent 沙盒模式

对于 agent 沙盒，从运行时变体构建派生镜像，并在镜像构建阶段安装第三方包。
运行时变体移除了 pip，不要指望在容器运行时执行 `pip install`。

```dockerfile
FROM oaklight/snugpy:0.1.0-runtime
COPY app/ /app/
USER 65532
ENTRYPOINT ["python3.14", "/app/main.py"]
```

应用需要 numpy 或 pandas 等包时，在带完整 CPython 的 builder 阶段安装，再把
生成的 `site-packages` 复制进 `runtime` 镜像。发布前按 CPython 3.14 校验
wheel ABI。

## 安全边界

镜像减少安装内容，但不定义沙盒。Dockerfile 没有配置 seccomp、AppArmor、
capabilities、只读根或资源限制。请在运行容器时设置这些控制。`static-lean`
解释器是非 PIE。

完整边界和部署清单见[安全与沙盒限制](../concepts/security.md)。

## 限制

- 发布工作流只发布 `linux/amd64` 镜像，不发布多架构 manifest。
- scratch 镜像没有 shell、包管理器或用户态工具。
- 归档和镜像不捆绑外部 C 库。scratch 镜像包含固定 soname 集合和 CA 文件。
- `runtime-nano` 首次导入时编译模块。
- `static-lean` 是非 PIE。容器或 VM 是安全边界。
