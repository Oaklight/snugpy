# 变更日志

权威变更日志位于仓库
[`CHANGELOG.md`](https://github.com/Oaklight/snugpy/blob/main/CHANGELOG.md)。它遵循
Keep a Changelog 和 Semantic Versioning。

## 0.1.0

- 首次公开发布 SnugPy 构建和测量工具链。
- 七个 build profile：`baseline`、`size`、`lto`、`static`、`clang-oz`、`lean`、
  `static-lean`。
- 七个发行变体：`headless`、`headed`、`test`、`micro`、`nano`、`runtime`、
  `runtime-nano`。
- Debian slim、distroless 和 `scratch` 运行时镜像。
- ABI 验证、确定性 `tar.xz` 打包、外部库清单，以及体积、启动、RSS 和工作负载测量。
- 用于 PyPI、Docker Hub 和 GitHub Releases 的 GitHub Actions 发布工作流。

## 已知限制

- 只有 `linux-x86_64` 上的 CPython `3.14.9` 是批准发布目标。
- `static-lean` 是非 PIE。
- 运行时变体不包含 pip、`ensurepip`、头文件或构建工具。
- 归档不捆绑外部 C 库。
- `runtime-nano` 首次导入模块时编译。
- macOS 归档引用 Homebrew dylib；Windows 产物是 `tar.xz` 布局，不是安装器。
