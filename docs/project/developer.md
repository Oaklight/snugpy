# 开发者指南

## 仓库布局

```text
configs/         版本、目标、profile、发行变体、发布选择
snugpy_build/    CLI 和构建/验证/打包/测量/报告模块
scripts/         Shell 入口和 conda 环境设置
tests/           单元测试、运行时烟测、C ABI 烟测模块
benchmarks/      CPU 和 I/O 工作负载
docker/          Debian、distroless、scratch 运行时镜像
.github/         CI、原生构建、基准和发布工作流
results/         各单元元数据和纳入版本控制的汇总报告
sources/         已验证的 CPython 和 zerodep 源码（忽略）
work/            各单元构建树（忽略）
out/            各单元安装前缀（忽略）
dist/            发行归档（忽略）
```

文档站点是独立的 orphan 分支，以 `docs_en/` 和 `docs_zh/` worktree 挂载。

## 开发环境

```bash
./scripts/setup-conda.sh "$HOME/ml_lab/envs/snugpy"
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate "$HOME/ml_lab/envs/snugpy"
./scripts/check-deps.sh
```

环境包含 Python 3.12、GCC、Clang、`lld`、binutils、`patchelf`、`hyperfine`、
GNU `time`、ShellCheck、`go-shfmt` 和 CPython 可选库依赖。
`SNUGPY_CONDA_PREFIX` 优先于 `CONDA_PREFIX`。SnugPy 丢弃 conda 激活时的编译
参数，只应用所选 profile 的参数和必需的 include/library 路径。

## 检查

```bash
make check
```

它运行：

- `python -m unittest discover -s tests -v`
- `python -m compileall -q snugpy_build tests benchmarks`
- 对 `scripts/*.sh`、`install.sh`、`uninstall.sh` 运行 ShellCheck
- 对相同脚本运行 `shfmt -d`

59 个单元测试覆盖配置校验、profile 参数、发行排除规则、路径穿越拒绝、确定性
归档、许可证暂存、指标解析和报告生成。它们不构建 CPython。

运行时检查是另一组命令：

```bash
./scripts/test.sh 3.14 <profile> linux-x86_64 --smoke
./scripts/test.sh 3.14 static-lean linux-x86_64 --full --network
```

完整模式运行 CPython 回归测试和固定的 zerodep 测试。`eligible` 要求完整模式
且没有失败或跳过的门禁。烟测不是发布门禁。

## 修改配置

在 `configs/profiles.toml` 中增加 profile：

```toml
[profiles.example]
description = "What this profile tests"
cc = "clang"
cxx = "clang++"
configure = ["--enable-shared", "--with-ensurepip=install"]
cflags = "-Oz"
cppflags = ""
cxxflags = ""
ldflags = ""
experimental = true
```

`external_libs` 默认使用工具链环境。只有目标有文档化的系统库环境时，才设置
`external_libs = "system"`。

在 `configs/distributions.toml` 中增加发行变体：

```toml
[variants.example]
description = "What this variant keeps"
exclude = [
  "lib/python*/test",
  "lib/python*/ensurepip",
]
smoke_imports = ["ssl", "sqlite3", "ctypes", "json", "asyncio"]
```

排除规则相对于前缀，使用 `/`，不能包含 `..` 或绝对路径。匹配到目录时，目录
内容都会被排除。Windows 的 `Lib`、`DLLs` 和 `Scripts` 会先归一化为 POSIX
布局再匹配。每条新排除规则都要增加单元测试。

在 `configs/targets.toml` 中增加目标，写明受支持的平台（`linux`、`macos`、
`windows`）、架构（`x86_64`、`arm64`、`aarch64`）、runner 和构建后端
（`configure` 或 `pcbuild`）。`pcbuild` 只适用于 Windows。

在 `configs/versions.toml` 中增加 CPython 版本，写明完整 HTTPS URL、64 位
SHA-256、40 位 Git commit 和相对 `source_dir`。不要在原版本键上换成不同归档；
应使用新版本键并做发布决策。

## 构建和打包命令

```bash
python -m snugpy_build.cli list
python -m snugpy_build.cli paths 3.14 static-lean linux-x86_64
python -m snugpy_build.cli build 3.14 static-lean linux-x86_64 --dry-run
python -m snugpy_build.cli build 3.14 static-lean linux-x86_64 --jobs "$(nproc)"
python -m snugpy_build.cli test 3.14 static-lean linux-x86_64 --smoke
python -m snugpy_build.cli package 3.14 static-lean linux-x86_64 \
  --distribution headless --distribution runtime-nano
python -m snugpy_build.cli measure 3.14 static-lean linux-x86_64 --runs 10
python -m snugpy_build.cli report
```

省略 `--distribution` 时，`package` 构建全部七个已配置变体。这与部分
Makefile 帮助文本不同；以实现为准。

## 发布流程

`.github/workflows/release.yml`：

1. 校验 CPython 版本固定和已批准的发布选择。
2. 在 `debian:bookworm` 中构建 `static-lean`。
3. 运行 `test --full --network --jobs 1`，要求 `eligible: true`。
4. 打包并测量所有发行变体。
5. 运行 `scripts/check-abi.sh`。
6. 发布 CLI 到 PyPI、推送 Docker 镜像，并创建带归档、校验和和报告的 GitHub
   Release。

工作流需要 `PYPI_API_TOKEN`、`DOCKERHUB_USERNAME` 和 `DOCKERHUB_TOKEN`。除非
相同门禁已通过，不要从本地构建发布。`release-selection.toml` 只批准
`linux-x86_64` 上的 `static-lean`。

## 文档工作流

文档分支是各自有根 commit 的 orphan 分支。不要把它们 rebase 到 `main`，也不
要为了托管而重写历史。它们已经包含 Zensical 和 ReadTheDocs 配置。

```bash
# 在主检出中
git worktree add docs_en docs_en
git worktree add docs_zh docs_zh

# 同时编辑两个站点，然后在每个 worktree 中：
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
zensical build
```

保持页面结构和事实同步。每个分支分别用显式路径提交。两个构建都通过后再推送。

## 提交约定

- 使用 `feature/`、`fix/`、`docs/`、`refactor/`、`test/` 等分支前缀。
- 显式暂存文件。不要使用 `git add -A .` 或 `git add .`。
- commit message 简洁，聚焦本次变更。
- 不要添加 AI co-author trailer。
- 提交前审查并测试生成的变更。

## 需要保留或谨慎修复的已知问题

- `metrics.py` 的核心统计漏掉 `libpython3.14.so.1.0`。修改已发布的核心数字
  或 Pareto 报告前，先加测试并修复。
- 审计 commit 的 `package.py` 只在所有选中变体完成后才写元数据。本地 `main`
  工作树现在记录各变体状态，并有回归测试。修复发布时保持文档和实现同步。
- conda lock 仅限 Linux x86-64。不要暗示 macOS 或 Windows 原生构建使用它。
- `results/` 是快照。发布新声明前，用真实矩阵刷新。
- `metrics.py` 把 `extension_inventory_diff` 写为 null。当前没有标准库清单
  门禁；不要把它描述为已实现。
