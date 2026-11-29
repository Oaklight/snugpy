# CLI 与 Make 目标

## `snugpy` CLI

| 命令 | 动作 |
| --- | --- |
| `snugpy list` | 列出已配置的版本、目标、profile 和发行变体 |
| `snugpy paths VERSION PROFILE TARGET` | 输出一个构建单元的规范路径 |
| `snugpy fetch VERSION` | 下载并验证固定 CPython 源码 |
| `snugpy build VERSION PROFILE TARGET` | 构建一个隔离 profile |
| `snugpy test VERSION PROFILE TARGET` | 运行烟测或完整兼容性门槛 |
| `snugpy measure VERSION PROFILE TARGET` | 测量体积、依赖、启动和 RSS |
| `snugpy package VERSION PROFILE TARGET` | 创建并验证发行归档 |
| `snugpy report` | 汇总指标到 `summary.csv` 和 `report.md` |
| `snugpy deps` | 输出目标需要的 apt 包 |

常用参数：

```bash
snugpy fetch 3.14 --zerodep
snugpy build 3.14 static-lean linux-x86_64 --jobs 8
snugpy test 3.14 static-lean linux-x86_64 --full --network
snugpy package 3.14 static-lean linux-x86_64 --distribution runtime-nano
snugpy measure 3.14 static-lean linux-x86_64 --runs 20
```

## Make 目标

| 命令 | 动作 |
| --- | --- |
| `make conda` | 创建或更新 conda 工具链 |
| `make lock` | 从当前前缀写入 `conda-linux-64.lock` |
| `make check` | 单元测试、`compileall`、ShellCheck 和 `shfmt -d` |
| `make fetch` | 验证并解压固定 CPython 和 zerodep 源码 |
| `make build PROFILE=size` | 构建一个隔离 profile |
| `make test PROFILE=size` | 运行烟测和 ABI 门槛 |
| `make test-full PROFILE=size` | 运行完整 CPython 和 zerodep 测试 |
| `make measure PROFILE=size RUNS=20` | 收集体积、启动、RSS 和工作负载数据 |
| `make package PROFILE=size` | 为全部发行变体创建 strip 归档 |
| `make report` | 写入 `results/summary.csv` 和 `results/report.md` |
| `make matrix` | 运行全部七个 profile，不因无关失败停止 |
| `make images PROFILE=static-lean IMAGE_TAG=0.1.0` | 本地构建运行时镜像 |
| `make publish-images PROFILE=static-lean IMAGE_TAG=0.1.0` | 构建、烟测并推送镜像 |
| `make clean` | 删除 `work/`、`out/` 和 `dist/` |

直接脚本按位置参数接收 `VERSION`、`TARGET` 和 `PROFILE`。

## 原生构建单元

| 目标 | Runner | Profile | 后端 |
| --- | --- | --- | --- |
| `linux-x86_64` | `ubuntu-24.04` / Debian 12 容器 | `static-lean` | `configure` |
| `linux-arm64` | `ubuntu-24.04-arm` / Debian 12 容器 | `static-lean` | `configure` |
| `macos-arm64` | `macos-15` | `macos-static` | `configure` |
| `macos-x86_64` | `macos-15-intel` | `macos-static` | `configure` |
| `windows-x86_64` | `windows-2025` | `windows-release` | `pcbuild` |
