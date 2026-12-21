# 常见问题

## SnugPy 是新的 Python 实现吗？

不是。它构建 CPython 3.14.9。`sys.implementation.name` 是 `cpython`，C 扩展
ABI 是 CPython 3.14 ABI，wheel 使用 `cp314` 标签。

## `pip install snugpy` 会安装 Python 运行时吗？

不会。PyPI 包是构建和测量 CLI。运行时请使用发行归档或 Docker 镜像。参见
[安装](../getting-started/installation.md)。

## 该选哪个发行变体？

- 需要 pip、venv、头文件和通用环境：`headless`。
- 带预装包的应用镜像：`runtime`。
- 镜像体积优先于首次导入成本：`runtime-nano`。
- 不需要 `site-packages`：`micro` 或 `nano`。
- 只做兼容性测试和完整 CPython 对比：`test`。

参见[选择发行变体](../getting-started/distributions.md)。

## 为什么运行时没有 pip？

`micro`、`nano`、`runtime` 和 `runtime-nano` 移除了 pip 和 `ensurepip`。请
在镜像构建阶段安装包，或使用带 pip 和 venv 的 `headless`。参见
[pip 与 venv](../guides/pip-venv.md)。

## SnugPy 能替换 conda 环境里的 Python 吗？

0.1.0 不能。名为 `snugpy` 的 conda 包不满足对 `python` 或 `python_abi` 的
依赖。CLI 用 `python -m pip install snugpy`，运行时使用归档或镜像。参见
[Conda](../guides/conda.md)。

## SnugPy 是安全沙盒吗？

不是。它不过滤系统调用，也不施加资源限制。`static-lean` 是非 PIE。请把容器
或 VM 作为安全边界。参见[安全与沙盒限制](../concepts/security.md)。

## 为什么 `runtime-nano` 启动更慢？

它移除了 `__pycache__`，模块在首次导入时编译。启动延迟优先于镜像体积时使用
`runtime`。具体差异取决于工作负载和文件系统，SnugPy 不发布统一的启动惩罚
数字。

## SnugPy 支持 PyTorch 吗？

`size` 和 `static` profile 在 `rbh101` 上通过了真实 PyTorch 2.11.0+cu128
H100 matmul、backward 和优化器检查。被审计的 `lean` 构建因移除 docstring 而
在 `import torch` 失败。恢复 docstring 的隔离重建通过，该配置已进入本地
`main` 工作树。`static-lean` 仍移除 docstring，其 torch 支持未测试。参见
[H100 上的 PyTorch](../guides/torch-h100.md)。

## 启用了 CPython JIT 吗？

没有。SnugPy 没有 profile 启用 `--enable-experimental-jit`。JIT 实验进行中，
没有已验证结果。参见 [JIT 实验](../guides/jit.md)。

## 运行时真的只有 29 KB 吗？

不是。`core_stripped_bytes` 指标统计启动器和 `libpython3.so` 链接器 shim，
漏掉了真正的共享运行时 `libpython3.14.so.1.0`。远端 `size` 构建的解释器加
libpython 为 25,910,656 字节（未 strip），strip 后 4,949,952 字节。发行对比
请使用已安装和归档体积。参见[基准测试](../guides/benchmarks.md)。

## 为什么 `rbh101` 上 `headed` 打包失败？

构建环境有 Tk 但没有 X11 头文件，CPython 因此没有构建 `_tkinter`。`_dbm` 也
因缺少 ndbm 头文件而缺失。这些失败影响该宿主上的所有 profile。`headless`
按设计排除 Tk，并通过自己的烟测。

## 为什么打包失败后曾经没有 `package.json`？

在审计 commit 上，打包器只在所有选中变体完成后才写元数据，因此 `headed`
烟测失败会丢弃成功变体的元数据。本地 `main` 工作树现在记录每个变体的状态，
写入带 `failures` 列表的 `package.json`，并在所选变体失败时返回 1。参见
[打包产物](../guides/package.md)。

## macOS 和 Windows 产物受支持吗？

它们是 CI 已验证，不是已批准发布。macOS 归档按绝对路径引用 Homebrew dylib。
Windows 产物是 `tar.xz` 布局，不是安装器。参见[兼容性](../concepts/compatibility.md)。

## 为什么文档分支是 orphan 分支？

`docs_en` 和 `docs_zh` 各自有与 `main` 无关的单根历史。这是有意设计：站点有
独立的版本历史，并以 worktree 挂载。ReadTheDocs 使用现有的 `zensical` 配置
构建。把它们重写或 rebase 到 `main` 不会改善 ReadTheDocs 构建，反而会危及
已发布历史，因此保留现有分支。

## 如何构建文档？

在任一文档 worktree 中：

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
zensical build
```

输出在 `site/`。请保持 `docs_en` 和 `docs_zh` 同步。

## 基准日志在哪里？

CI 快照在 `main` 的 `results/report.md`。2026-12-19 的远端审计日志在
`rbh101` 的 `~/projects/snugpy-rbh101/repo/logs/`。参见
[验证证据](verification.md)。
