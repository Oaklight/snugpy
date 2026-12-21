# 选择发行变体

SnugPy 有两个独立概念：

- **profile** 控制编译器参数和 CPython configure 选项。
- **发行变体**控制保留安装前缀中的哪些文件。

每个 profile 都能生成每个发行变体。发布 profile 是 `static-lean`；默认发行
变体是 `headless`。

## 发行变体

| 发行变体 | 移除内容 | 烟测导入 | 用途 |
| --- | --- | --- | --- |
| `headless`（默认） | 测试、仅测试扩展、IDLE、Tk、静态归档、`python.o` | `ssl`、`sqlite3`、`ctypes` | 服务器和通用容器 |
| `headed` | 测试、仅测试扩展、开发归档和目标文件 | `ssl`、`sqlite3`、`ctypes`、`tkinter` | 需要 Tk/IDLE 的工作站 |
| `test` | 无 | `ssl`、`sqlite3`、`ctypes`、`test` | 完整 CPython 对比和兼容性测试 |
| `micro` | 安装器、文档、测试、头文件、开发文件、Tk、curses、dbm、readline | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` | 仅标准库 agent 沙盒 |
| `nano` | `micro` 加 `__pycache__` | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` | 最小仅标准库镜像 |
| `runtime` | `micro` 布局，无 pip，保留 `site-packages` | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` | 带预装包的 agent 沙盒 |
| `runtime-nano` | `runtime` 加移除 `__pycache__` | `ssl`、`sqlite3`、`ctypes`、`json`、`asyncio` | 最小带预装包 agent 沙盒 |

`headless`、`headed` 和 `test` 保留 `include/`、`config-*/Makefile`、
`ensurepip`、`venv` 和 `site-packages`，因此 `pip install` 和 `venv` 可用。
`micro`、`nano`、`runtime` 和 `runtime-nano` 是纯运行时：无 pip、无 venv、
无头文件、无构建脚本、无 `pydoc_data`，也没有测试或终端 UI 扩展模块。

`headless` 和 `headed` 只移除测试专用扩展（`_test*`、`_ctypes_test`、
`xxlimited*`、`xxsubtype`、`_xxtestfuzz`），保留 curses 和 readline。
`runtime` 保留 `site-packages`，镜像构建时安装的包会保留；只移除 pip、
setuptools、`ensurepip` 和 `bin/pip*`。`nano` 和 `runtime-nano` 还移除预编译
字节码，每个进程首次导入时会编译模块。

## 该选哪个？

需要能创建虚拟环境和安装包的通用 Python 时，使用 `headless`。它是默认变体，
也是非测试变体中最灵活的。

构建应用镜像时使用 `runtime`。它保留 `site-packages`，镜像构建阶段安装的
numpy、pandas 等包会保留。它移除 pip、`ensurepip`、头文件和构建文件。

镜像体积是首要约束时使用 `runtime-nano`。它还移除预编译字节码，每个进程首次
导入时编译模块，尤其在只读文件系统上会有启动成本。

不需要 `site-packages` 时使用 `micro` 或 `nano`。它们比 runtime 变体更小，
但不能携带预装第三方包。

只在兼容性检查和完整 CPython 对比时使用 `test`。它包含 CPython 测试套件，体积
大得多。

## 归档命名

变体名附加在归档文件名后：

```text
snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz
```

名称包含产品版本、CPython 版本、目标、profile 和发行变体。发布或缓存产物时
保留全部五段。

## 打包行为

打包器复制并 strip 一次前缀，再从同一棵暂存树生成所选变体。省略
`--distribution` 时构建全部七个变体。重复该参数可选择多个：

```bash
./scripts/package.sh 3.14 static-lean linux-x86_64 \
  --distribution headless --distribution runtime-nano
```

每个归档都会解压并做烟测。在因未构建 `_tkinter` 而无法通过 `headed` 的宿主
上，全变体运行可能在写入 `package.json` 前中止。请显式选择通过的变体。参见
[打包产物](../guides/package.md)。
