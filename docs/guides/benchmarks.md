# 基准测试与复现

SnugPy 测量体积、启动时间、驻留内存和两个小型工作负载。本页说明数字的含义、
来源和复现方法，并记录已知的测量缺陷。

## 数据来源

| 来源 | 日期 | 范围 |
| --- | --- | --- |
| `results/report.md` 和 `results/summary.csv` | 2026-11-28 | `linux-x86_64` CI 矩阵，CPython 3.14.9 |
| CI run `45948508874`，commit `39329e3` | 2026-11 | 六个 conda 链接 profile 单元 |
| Benchmark run `46067091932`，commit `9e6fc6b` | 2026-11 | `static-lean` 发布门禁、指标和镜像 |
| Native workflow run `46144504007`，commit `b8e2d8f` | 2026-11 | 四个原生目标 |
| `rbh101` 远端审计，commit `baaaf0c` | 2026-12-19 | `size`、`static`、`lean` profile，包括 torch |

仓库中的 `results/` 是快照，不会随每个 commit 重新生成。它是上述运行的证据，
不是实时仪表盘。

## Profile 矩阵

`已安装`和`归档`是默认 `headless` 发行变体。启动时间是热缓存
`python -c pass` 在配置次数下的中位数。RSS 是同一命令的峰值。数据来自
`results/report.md`。

| Profile | Headless 已安装 | Headless 归档 | 启动 | 峰值 RSS |
| --- | ---: | ---: | ---: | ---: |
| `baseline` | 71,938,414 | 12,364,144 | 9.273 ms | 10,280 KiB |
| `size` | 69,929,173 | 11,752,804 | 9.609 ms | 9,060 KiB |
| `lto` | 69,716,861 | 11,721,212 | 10.716 ms | 8,872 KiB |
| `static` | 69,850,724 | 11,743,108 | 9.944 ms | 8,860 KiB |
| `clang-oz` | 69,796,546 | 11,757,624 | 10.398 ms | 8,736 KiB |
| `lean` | 68,408,095 | 11,453,428 | 10.325 ms | 8,344 KiB |
| `static-lean` | 69,146,001 | 11,396,640 | 13.873 ms | 7,516 KiB |

该快照只有 `static-lean` 标记为 eligible。其他单元是对比构建，不是已批准的
发布产物。启动中位数在不同 CI 运行之间会相差数毫秒，只能作数量级参考，不能
作为稳定的 profile 排名。

## `core` 指标低估运行时

`metrics.py` 的核心文件列表只匹配名称以 `libpython` 或 `python` 开头、后缀为
`.so`、`.dylib` 或 `.dll` 的文件。Linux 上真正的共享运行时
`libpython3.14.so.1.0` 后缀是 `.0`，因此被排除；15 KB 的 `libpython3.so`
链接器 shim 被计入。

后果：

- 报告的 `core_unstripped_bytes` 和 `core_stripped_bytes` 是启动器加 shim，
  不是运行时。不要把它们当作解释器体积引用。
- 报告的 Pareto 前沿使用同一个低估值。修复前，前沿无效。
- `_external_libraries()` 也从核心列表出发。发布 ABI 门禁请使用
  `scripts/check-abi.sh`，不要把 metrics 清单当作完整清单。
- 已安装和归档体积不受此 bug 影响。

远端审计验证的修正值：

| Profile | 解释器 + libpython，未 strip | Strip 后 | 范围 |
| --- | ---: | ---: | --- |
| `size` | 25,910,656 | 4,949,952 | `bin/python3.14` 加 `lib/libpython3.14.so.1.0` |
| `lean`（原始） | 20,081,296 | 4,209,856 | 同一范围；strip 值来自 headless 树 |
| `static` | 25,785,776 | 4,857,280 | 静态 libpython 可执行文件 |

`size` 的 `libpython3.so` shim 为 15,368 字节，`lean` 为 15,304 字节。
`readelf -d` 显示 `bin/python3.14` 依赖 `libpython3.14.so.1.0`，不是 shim。

## 发行变体体积

`static-lean`，`linux-x86_64`，来自 CI benchmark 快照：

| 发行变体 | 已安装字节 | 归档字节 | 烟测导入 |
| --- | ---: | ---: | --- |
| `headed` | 78,112,743 | 12,450,960 | `ssl`、`sqlite3`、`ctypes`、`tkinter` |
| `headless` | 69,146,001 | 11,396,640 | `ssl`、`sqlite3`、`ctypes` |
| `micro` | 49,003,849 | 6,568,892 | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` |
| `nano` | 17,244,968 | 3,722,400 | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` |
| `runtime` | 49,003,968 | 6,563,328 | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` |
| `runtime-nano` | 17,245,087 | 3,724,212 | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` |
| `test` | 254,108,716 | 27,283,788 | `ssl`、`sqlite3`、`ctypes`、`test` |

`runtime-nano` 比 `nano` 大 119 字节，因为它保留 `site-packages`。`nano` 是
最小的仅标准库变体；`runtime-nano` 是能携带预装包的最小变体。

CI 快照中 `lto` 的 `test` 归档是 64.2 MiB 的异常值，其他 `test` 归档都接近
26 MiB。把它作为基线前需要先调查。

## 镜像体积

`static-lean`，`linux-x86_64`：

| 镜像 | 发行变体 | 最终字节 | MiB |
| --- | --- | ---: | ---: |
| Debian slim | `runtime` | 131,471,769 | 125.38 |
| Distroless | `runtime` | 75,338,025 | 71.85 |
| Scratch | `runtime` | 65,259,602 | 62.24 |
| Scratch | `runtime-nano` | 33,500,721 | 31.95 |

scratch 根文件系统贡献 16,255,634 字节，其余是已安装的 Python 树。

## 与其他运行时对比

该对比未做功能归一化。CPython 和 SnugPy 数字是已安装树和压缩归档。
MicroPython 和 PocketPy 数字是单个 strip 后的可执行文件。Monty 是已安装
二进制和 wheel。

| 运行时 | 实现方式 | 部署体积 |
| --- | --- | --- |
| CPython 3.14.9 完整 `test` 构建 | 参考实现 | 242.3 MiB 已安装 / 26.0 MiB `tar.xz` |
| SnugPy `static-lean` `runtime-nano` | CPython 3.14.9，裁剪并优化 | 16.4 MiB 已安装 / 3.5 MiB `tar.xz` |
| MicroPython 1.29.0 | 独立 C 实现 | 0.82 MiB strip 后 Unix 二进制 |
| PocketPy 2.2.0 | 独立 C11 实现 | 0.59 MiB strip 后 CLI |
| Monty 1.7.0 | 独立 Rust 实现 | 34.7 MiB 已安装二进制 / 16.3 MiB wheel |

MicroPython 和 PocketPy 于 2026-11-28 从 tag 源码构建。Monty 1.7.0 是 PyPI
的 manylinux x86-64 wheel。SnugPy 归档大于这些子集解释器，这是完整 CPython
兼容性的代价。Monty 提供 VM 级资源限制和基于能力的沙盒，SnugPy 不提供。

## 工作负载

`measure` 记录：

- `startup_s`：`python -S -c pass`
- `startup_normal`：`python -c pass`
- `startup_imports`：`python -c 'import asyncio, ssl, sqlite3'`
- `python -c pass` 的峰值 RSS
- `benchmarks/workloads/cpu_bound.py`
- `benchmarks/workloads/io_bound.py`

每条命令使用 `--runs` 次重复，默认 10 次。`--skip-perf` 只记录体积和依赖数据。

## 复现

```bash
./scripts/setup-conda.sh "$HOME/ml_lab/envs/snugpy"
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate "$HOME/ml_lab/envs/snugpy"

./scripts/check-deps.sh
./scripts/fetch.sh 3.14 --zerodep
./scripts/build.sh 3.14 static-lean linux-x86_64 --jobs "$(nproc)"
./scripts/test.sh 3.14 static-lean linux-x86_64 --full --network
./scripts/package.sh 3.14 static-lean linux-x86_64
./scripts/measure.sh 3.14 static-lean linux-x86_64 --runs 10
./scripts/check-abi.sh out/v3.14.9/linux-x86_64/static-lean
./scripts/report.sh
```

`static-lean` 必须在带文档所述系统库的 Debian 12 环境中构建。缺少
`/usr/include/openssl/ssl.h` 的宿主会生成没有 `_ssl` 和 `_hashlib` 的运行时；
这是环境失败，不是有效测量。

镜像测量：

```bash
./scripts/image-size.sh 3.14 static-lean linux-x86_64 \
  debian:bookworm-slim runtime
IMAGE_DOCKERFILE=docker/runtime-scratch.Dockerfile \
  ./scripts/image-size.sh 3.14 static-lean linux-x86_64 \
  debian:bookworm-slim runtime-nano
```

## 复现边界

- 源码固定不可变：CPython `v3.14.9`，commit
  `ead82c07db1f111d613926ed1b6667411d768125`，SHA-256
  `e02d9ac21cebda6e46435369744a92c65cc7cd8669697694122cf97ffacd1e53`。
- 暂存树和压缩器相同时，归档字节确定。压缩器版本不同可能改变字节。
- conda lock 仅限 Linux x86-64。macOS 和 Windows 原生构建使用各自平台工具链。
- 审计 commit 上，变体烟测失败会在写入 `package.json` 前中止打包。本地
  `main` 工作树现在记录各变体状态，并写入带 `failures` 列表的元数据。所选
  变体失败时 CLI 返回 1。
- 远端 GPU 结果是共享 GPU 上的兼容性检查，不是基准数据。

参见[验证证据](../reference/verification.md)了解远端检查和日志。
