# CPython JIT 实验（进行中）

状态：进行中。SnugPy 没有 profile 启用 CPython 实验性 JIT，也没有已验证的
SnugPy JIT 结果。不要仅凭 CPython 版本推断 JIT 支持。

## 当前状态

CPython 3.14 提供上游实验性 JIT，由 `--enable-experimental-jit` configure
选项控制。SnugPy 的九个 profile 都没有传入该选项。远端构建宿主的 `configure`
日志包含 `checking for --enable-experimental-jit` 探测，但生成的 static-lean
配置中 `JIT_STENCILS_H` 和 `REGEN_JIT_COMMAND` 为空。没有 SnugPy 构建在启用
JIT 的情况下接受过测试。

这与 `lean` 的 docstring 问题是两件事。启用 JIT 会是新的构建配置，需要单独
验证。

## 有效实验必须记录的内容

1. 在 `configs/profiles.toml` 中增加专用可选 profile，写明准确的 configure
   选项和编译器参数。
2. 构建日志证明 JIT 确实启用，而不只是 `configure` 做过探测。
3. 该 profile 的烟测、ABI、`zerodep` 和完整 CPython 回归结果。
4. 各发行变体的烟测结果。JIT 可能改变运行时需要的文件和库。
5. 在同一宿主和工具链上，与不带 JIT 的同一 profile 对比体积、启动和工作负载。
6. 所有失败，包括架构相关失败。`linux-x86_64` 是唯一发布目标；其他目标上的
   JIT 结果不能直接转移。

撰写本文时，仓库中没有这样的 profile 或结果集。在此之前，JIT 仍是开放实验，
不作体积或性能声明。

## 相关证据

- [基准测试与复现](benchmarks.md)描述已测量的非 JIT profile。
- [H100 上的 PyTorch](torch-h100.md)描述另一项实验及其限制。
