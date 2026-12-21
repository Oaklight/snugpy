# H100 上的 PyTorch（实验证据）

状态：下列特定远端检查为已验证；发布产物和 `static-lean` 为未验证。这些是
兼容性实验，不是性能基准，也不是发布门禁。

## 环境

- 宿主：`rbh101.cels.anl.gov`，2026-12-19。
- Wheel：`torch-2.11.0+cu128-cp314-cp314-manylinux_2_28_x86_64.whl`
  （820,329,031 字节），复用 pip 缓存。
- 配套包：`triton 3.6.0` cp314 和 `cuda-bindings 12.9.7` cp314。CUDA 12.8
  用户态库来自现有环境，复制到测试安装中。`pip check` 报告无损坏依赖。
- GPU：NVIDIA H100 NVL，计算能力 `(9, 0)`。`torch.version.cuda` 为 `12.8`，
  `torch.cuda.is_available()` 为 true。
- 未安装 NumPy。PyTorch 给出警告；测试的 matmul、autograd 和优化器路径不依赖它。
- Torch 只安装到 `/tmp` 测试前缀或 venv，没有写入共享 `out/` 前缀。

GPU 与其他工作共享。日志中的计时受争用影响，本文不作为性能结果报告。

## 按 profile 的结果

| Profile | 上下文 | 结果 | 证据 |
| --- | --- | --- | --- |
| `size` | 基础前缀加 `/tmp` 包覆盖 | 通过，exit 0 | 8192x8192 FP32 matmul、loss backward、SGD step；输出有限，梯度和更新非零 |
| `size` | 解压的 `headless` 归档 | 通过，exit 0 | 相同检查 |
| `size` | 隔离 venv | 通过，exit 0 | 相同检查 |
| `static` | 基础前缀加 `/tmp` 包覆盖 | 通过，exit 0 | 4096x4096 matmul、backward、SGD step |
| `static` | 隔离 venv | 通过，exit 0 | 相同检查 |
| `lean`（审计 commit `baaaf0c`） | 基础前缀和 venv | **失败** | `import torch` 在 `torch/distributed/rpc/api.py` 断言失败 |
| `lean` 恢复 docstring 的隔离重建 | 基础前缀和 venv | 通过，exit 0 | matmul 和 backward 匹配 CPU 参考；SGD 更新参数 |
| `lean`（当前本地 `main`） | 任意 | **未重跑** | 合入配置与隔离修复一致；H100 证据来自隔离重建 |
| `static-lean` | 任意 | **未测试** | 当前配置仍设置 `--without-doc-strings` |

`size` 的三个上下文都报告 `matmul_finite=true` 和 `optimizer_step_ok=true`。
`nvidia-smi` 采样确认测试进程在分配的 GPU 上。

`static` 是静态 libpython 构建：`python3.14` 未 strip 为 25,785,776 字节，
`strip --strip-unneeded` 后为 4,857,280 字节。`Py_ENABLE_SHARED=0`，
`libpython3.14.a` 为 40,980,054 字节。这是 `static` profile，不是
`static-lean`。

## `lean` 失败和候选修复

审计 commit 上的 `lean` profile 向 CPython configure 传入
`--without-doc-strings`。生成的解释器以 `WITH_DOC_STRINGS=0` 编译 Python
代码，包括导入时的 torch 模块。Torch 2.11 的 RPC 模块需要方法 docstring：

```text
File ".../torch/distributed/rpc/api.py", line 533, in <module>
    assert docstring is not None, "RRef user-facing methods should all have docstrings."
AssertionError: RRef user-facing methods should all have docstrings.
```

`python -O` 不能绕过；下一行会失败：
`AttributeError: 'NoneType' object has no attribute 'replace'`。

A/B 对照使用保留 docstring 的 `baseline` 解释器，同一 torch 栈导入并运行成功。
因此失败与构建选项相关，与 GPU 栈无关。

隔离实验只移除该参数：

```diff
-configure = ["--enable-shared", "--with-ensurepip=install", "--without-doc-strings"]
+configure = ["--enable-shared", "--with-ensurepip=install"]
```

重建后的 `lean` 解释器报告 `WITH_DOC_STRINGS=1`。Torch 在基础和 venv 上下文
均通过。前向和反向结果匹配 CPU 参考（`allclose_cpu=true`），SGD 步骤改变了
参数。`headless` 和 `nano` 打包烟测也通过。

相同修改已进入本地 `main` 工作树：`lean` 不再传 `--without-doc-strings`
（commit `ef3aae6`，merge 为 `47cbfff`）。撰写本文时，这些 commit 领先于
`origin/main`。H100 结果仍是 `baaaf0c` 上的隔离重建，不是合入后的 CI 运行。

`static-lean` 仍设置 `--without-doc-strings`；在该 profile 上测试前，torch
兼容性视为未验证。

## 同一实验的体积测量

这些是文件体积，不是运行时内存占用。

| Profile | 变体 | 已安装字节 | 归档字节 | 烟测 |
| --- | --- | ---: | ---: | --- |
| `size` | `headless` | 69,695,207 | 11,722,816 | 通过 |
| `size` | `nano` | 19,419,927 | 4,057,984 | 通过 |
| `size` | `runtime-nano` | 19,420,046 | 4,061,532 | 通过 |
| `static` | `headless` | 69,590,609 | 11,715,684 | 通过 |
| `static` | `nano` | 19,312,237 | 4,057,312 | 通过 |
| `static` | `runtime-nano` | 19,312,356 | 4,054,016 | 通过 |
| `lean`（原始） | `headless` | 68,410,933 | 11,450,364 | 通过 |
| `lean`（原始） | `nano` | 18,142,293 | 3,792,900 | 通过 |
| `lean`（恢复 docstring） | `headless` | 68,848,902 | 11,542,204 | 通过 |
| `lean`（恢复 docstring） | `nano` | 18,579,335 | 3,874,516 | 通过 |

`static` headless 归档的 SHA-256 与主 `dist` 归档一致
（`1e41986e…c941b`），这是该产物的一次跨宿主确定性检查。

## 证据边界

- 只测试了 H100 NVL。其他 GPU 型号和 CPU-only torch 不在日志覆盖范围内。
- wheel 和 CUDA 库由缓存和现有环境组装，不是可复现的安装配方。
- 不作吞吐、延迟或显存效率声明。
- Torch 测试不属于 SnugPy 发布工作流。
- 远端宿主因缺少 X11 头文件导致 `headed` 打包失败。这是宿主工具链缺口，不是
  torch 结果。

## 来源日志

在 `rbh101` 上：

```text
~/projects/snugpy-rbh101/repo/logs/snugpy-size-report.md
~/projects/snugpy-rbh101/repo/logs/snugpy-size-torch.log
~/projects/snugpy-rbh101/repo/logs/snugpy-static-torch.log
~/projects/snugpy-rbh101/repo/logs/snugpy-lean-report.md
~/projects/snugpy-rbh101/repo/logs/snugpy-lean-torch.log
```

参见[验证证据](../reference/verification.md)了解非 torch 检查，参见
[基准测试](benchmarks.md)了解 CI 体积数据。
