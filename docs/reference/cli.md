# CLI 与 Make 目标

## `snugpy` CLI

CLI 入口是 `snugpy = snugpy_build.cli:main`，需要 Python 3.10 或更新版本。
它构建的运行时是独立的 CPython 3.14.9 产物。

| 命令 | 作用 |
| --- | --- |
| `snugpy list` | 列出已配置的版本、目标、profile 和发行变体 |
| `snugpy paths VERSION PROFILE TARGET` | 打印一个构建单元的规范路径 |
| `snugpy fetch VERSION [--target TARGET] [--zerodep] [--force]` | 获取并校验固定的 CPython 源码 |
| `snugpy build VERSION PROFILE TARGET [--jobs N] [--no-clean] [--dry-run]` | 构建一个隔离 profile |
| `snugpy test VERSION PROFILE TARGET [--smoke\|--full] [--network] [--no-zerodep] [--jobs N]` | 运行烟测或完整兼容性门禁 |
| `snugpy measure VERSION PROFILE TARGET [--runs N] [--skip-perf]` | 测量体积、依赖、启动和 RSS |
| `snugpy package VERSION PROFILE TARGET [--distribution NAME ...]` | 创建并验证发行归档 |
| `snugpy report` | 汇总指标到 `summary.csv` 和 `report.md` |
| `snugpy deps [--target TARGET]` | 打印目标的 apt 包 |

`VERSION` 接受配置键、完整版本或 tag：`3.14`、`3.14.9` 或 `v3.14.9`。可选
目标参数默认使用第一个已配置目标。

示例：

```bash
snugpy fetch 3.14 --zerodep
snugpy build 3.14 static-lean linux-x86_64 --jobs 8
snugpy build 3.14 static-lean linux-x86_64 --dry-run
snugpy test 3.14 static-lean linux-x86_64 --full --network
snugpy test 3.14 static-lean linux-x86_64 --smoke --no-zerodep
snugpy package 3.14 static-lean linux-x86_64 --distribution runtime-nano
snugpy measure 3.14 static-lean linux-x86_64 --runs 20
snugpy deps --target linux-x86_64
```

门禁失败时 `test` 返回非零状态。完整模式下，单元不 eligible 也返回非零。

省略 `--distribution` 时，`package` 构建全部七个变体。重复该参数可选择多个。
失败变体保留归档和元数据；所选变体有失败时命令返回非零。

## Make 目标

| 命令 | 作用 |
| --- | --- |
| `make conda` | 创建或更新 conda 工具链 |
| `make lock` | 从当前前缀写 `conda-linux-64.lock` |
| `make check` | 单元测试、`compileall`、ShellCheck 和 `shfmt -d` |
| `make fetch` | 校验并解压固定的 CPython 和 zerodep 源码 |
| `make build PROFILE=size` | 构建一个隔离 profile |
| `make test PROFILE=size` | 运行烟测和 ABI 门禁 |
| `make test-full PROFILE=size` | 运行完整 CPython 和 zerodep 门禁 |
| `make measure PROFILE=size RUNS=20` | 收集体积、启动、RSS 和工作负载数据 |
| `make package PROFILE=size` | 为所有发行变体创建 strip 归档 |
| `make package PROFILE=size DISTRIBUTION=runtime-nano` | 创建并测试一个发行变体 |
| `make report` | 写 `results/summary.csv` 和 `results/report.md` |
| `make matrix` | 运行全部七个 Linux profile，不因无关失败停止 |
| `make images PROFILE=static-lean IMAGE_TAG=0.1.0` | 本地构建运行时镜像 |
| `make publish-images PROFILE=static-lean IMAGE_TAG=0.1.0` | 构建、烟测并推送镜像 |
| `make clean` | 删除 `work/`、`out/` 和 `dist/` |

直接脚本按位置接收 `VERSION`、`PROFILE`、`TARGET`。

## 原生构建单元

| 目标 | Runner | Profile | 后端 |
| --- | --- | --- | --- |
| `linux-x86_64` | `ubuntu-24.04` / Debian 12 容器 | `static-lean` | `configure` |
| `linux-arm64` | `ubuntu-24.04-arm` / Debian 12 容器 | `static-lean` | `configure` |
| `macos-arm64` | `macos-15` | `macos-static` | `configure` |
| `macos-x86_64` | `macos-15-intel` | `macos-static` | `configure` |
| `windows-x86_64` | `windows-2025` | `windows-release` | `pcbuild` |
