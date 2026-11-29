# 选择发行变体

SnugPy 有两个独立概念：

- **Profile** 控制编译器选项和 CPython configure 选项。
- **发行变体** 控制安装前缀中保留哪些文件。

每个 profile 都可以生成每个发行变体。发布 profile 是 `static-lean`，默认发行变体是
`headless`。

## 发行变体

| 发行变体 | 删除内容 | 保留 pip/venv | 用途 |
| --- | --- | --- | --- |
| `headless` | 测试、测试专用扩展、IDLE、Tk、静态归档 | 是 | 服务器和通用容器 |
| `headed` | 测试、测试专用扩展、开发归档 | 是 | 需要 Tk/IDLE 的工作站 |
| `test` | 不删除 | 是 | 完整 CPython 对比和兼容性测试 |
| `micro` | 安装器、文档、测试、头文件、Tk、curses、dbm、readline | 否 | 仅标准库的 agent 沙盒 |
| `nano` | `micro` 加 `__pycache__` | 否 | 最小仅标准库镜像 |
| `runtime` | `micro` 减去安装器；保留 `site-packages` | 否 | 带预装包的 agent 沙盒 |
| `runtime-nano` | `runtime` 加删除 `__pycache__` | 否 | 带预装包的最小沙盒 |

## 应该选哪个？

需要通用 Python、能创建虚拟环境和安装包时，使用 `headless`。它是默认变体，也是
`test` 之外最灵活的发行变体。

构建应用镜像时使用 `runtime`。它保留 `site-packages`，因此镜像构建阶段安装的
numpy、pandas 等包会保留。它删除 pip、`ensurepip`、头文件和构建文件。

镜像体积是首要约束时使用 `runtime-nano`。它还删除预编译字节码。每个进程第一次
导入模块时要编译，只读文件系统上会有启动开销。

镜像不需要 `site-packages` 时使用 `micro` 或 `nano`。它们比 runtime 变体小，但不能
携带预装第三方包。

`test` 只用于兼容性检查和与完整 CPython 的体积对比。它包含 CPython 测试套件，体积
大得多。

## 归档命名

发行变体名会附加到归档文件名：

```text
snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz
```

文件名包含产品版本、CPython 版本、目标、profile 和发行变体。发布或缓存产物时保留
这五个信息。
