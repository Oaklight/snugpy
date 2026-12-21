# 验证证据

本页区分发布证据和实验证据。通过的检查只适用于所指明的 profile、目标、产物
和宿主。

## 发布证据

`configs/release-selection.toml` 只批准一个单元：

```text
version 3.14 / target linux-x86_64 / profile static-lean / status approved
```

发布工作流校验该选择，在 `debian:bookworm` 中构建，运行
`test --full --network`，打包、测量，运行 `check-abi.sh`，并要求
`tests.json` 包含 `eligible: true`。Benchmark run `46067091932`（commit
`9e6fc6b`）记录该单元的完整 CPython 回归和 `zerodep` 门禁通过。

其他六个 Linux profile 和四个原生目标由 CI 构建并做烟测，未批准发布。原生
工作流使用原生 runner，不使用 QEMU。

## 仓库检查

2026-12-19 记录的深度审计：

- `python -m unittest discover -s tests -v`：被审计 commit 上 54 个测试通过。
- `python -m compileall -q snugpy_build tests benchmarks`：通过。
- 本地没有 `out/` 树，无法重新验证 ABI 或镜像。相关声明依赖已提交的 CI 结果。

本次文档更新另外对当前 `main` 工作树运行：

- `python3 -m unittest discover -s tests -v`：59 个测试，`OK`，exit 0。

单元测试断言 profile 参数，包括 `static-lean` 有、`lean` 没有
`--without-doc-strings`、发布选择、发行排除规则、确定性归档、单变体打包失败
和路径穿越拒绝。单元测试不构建 CPython。

## 远端宿主 `rbh101`

远端审计于 2026-12-19 在仓库 commit `baaaf0c` 上运行，使用隔离 worktree 和
`/tmp` 目录。没有 push、merge、重建共享树，也没有把 torch 装进 `out/`。

### `size` profile

环境：CPython 3.14.9，GCC 16.2.0，`-Os`，共享 libpython，分配 GPU 上的
H100 NVL。

以下检查 exit 0 通过：

- 解释器版本、`ssl`（OpenSSL 3.6.5）、默认 TLS 上下文，以及干净环境下访问
  PyPI 的 HTTPS。
- SQLite 内存查询、`ctypes.pythonapi`、`ensurepip`（pip 26.2.2）和
  `python -m pip`。
- venv 创建、venv 内导入和 `pip install six`。
- 原生 C 扩展编译和导入；`ping(41)` 返回 42，模块后缀为
  `.cpython-314-x86_64-linux-gnu.so`。
- 解压后的 `headless` 烟测导入。
- 真实 PyTorch 2.11.0+cu128 在基础前缀、解压的 `headless` 前缀和 venv 中完成
  matmul、backward 和 SGD。

失败和限制：

- `tests/smoke.py` 因构建环境缺少 `_tkinter` 和 `_dbm` 而 exit 1。其余七项
  检查通过。`headless` 按设计排除 Tk。
- `headed` 打包烟测因未构建 `_tkinter` 而失败。configure 日志显示缺少
  `X11/Xlib.h`。
- GPU 计时受争用影响，不是性能结果。

### `static` profile

环境：GCC 16.2.0，`-Os`，`--disable-shared`，静态 libpython。

以下检查 exit 0 通过：

- `ssl`、`_ssl`、`_hashlib`、`ctypes`、SQLite、`ensurepip`、pip 和 venv。
- 原生 C 扩展编译和导入。
- PyTorch 2.11.0+cu128 在基础前缀和隔离 venv 中完成 forward、backward 和
  优化器步骤。
- `Py_ENABLE_SHARED=0`，`LDLIBRARY=libpython3.14.a`。

打包烟测：`headless`、`micro`、`nano`、`runtime`、`runtime-nano` 和 `test`
通过；`headed` 因 `_tkinter` 失败。headless 归档 SHA-256 与主 `dist` 归档
一致（`1e41986e…c941b`）。

### `lean` profile

审计 commit `baaaf0c` 上的环境：Clang `-Oz`，共享 libpython，
`--without-doc-strings`。当前本地 `main` 的 `lean` 已不再传该选项。

- 核心运行时检查通过：SSL、ctypes、SQLite、ensurepip、pip/venv 和原生 C ABI。
- PyTorch 在基础前缀和 venv 中导入失败，因为 torch 需要 docstring。
  `python -O` 无效。
- 移除 `--without-doc-strings` 的隔离重建在两种上下文中通过同一 torch 检查。
  相同修改已进入本地 `main` 工作树。
- 原始和修复构建的 `headless`、`nano` 打包烟测均通过。

### 宿主级失败

`rbh101` 上所有 profile 都缺少 `_tkinter` 和 `_dbm`：

- `_tkinter`：`tk.h:99:13: fatal error: 'X11/Xlib.h' file not found`。
- `_dbm`：缺少 ndbm 兼容头文件。`_gdbm` 本身构建成功并存在。

这是工具链依赖缺口，不是特定 profile 的打包缺陷。conda 工具链有 Tk 但没有
X11 头文件，gdbm 包缺少 ndbm 兼容头文件。

### 打包元数据问题

审计 commit 上的 `package.py` 只在所有选中变体成功后才写 `package.json`。
`headed` 烟测失败会中止循环，成功变体的元数据也会丢失。隔离修复记录了每个
变体的状态并继续执行。

本地 `main` 工作树已包含该修复（commit `ef3aae6`，merge 为 `47cbfff`）：
失败变体保留归档，`package.json` 记录 `failures` 列表，只有所选变体失败时
CLI 才返回 1。撰写本文时，这些 commit 领先于 `origin/main`。

## 远端日志

日志在 `rbh101` 上，不在 Git 仓库中：

```text
~/projects/snugpy-rbh101/repo/logs/snugpy-size-report.md
~/projects/snugpy-rbh101/repo/logs/snugpy-size-torch.log
~/projects/snugpy-rbh101/repo/logs/snugpy-static-torch.log
~/projects/snugpy-rbh101/repo/logs/snugpy-lean-report.md
~/projects/snugpy-rbh101/repo/logs/snugpy-lean-torch.log
~/projects/snugpy-rbh101/repo/logs/matrix-20261219-131506.log
```

任务描述提到 `static-torch.log`；实际文件名是 `snugpy-static-torch.log`。

## 状态词

- `已验证`：所指命令或检查在所述范围内运行并通过。
- `失败`：所指检查运行并失败。失败已如实记录。
- `未验证`：该范围没有运行检查。
- `进行中`：工作已开始，但尚无已验证结果。
