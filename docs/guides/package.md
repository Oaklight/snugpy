# 打包产物

## 打包做什么

`scripts/package.sh` 复制一次安装前缀，strip 暂存树中 ELF 二进制和归档的调试
符号，然后为每个选中的发行变体写出一个确定性 `tar.xz` 归档。`out/` 下的原始
前缀保留符号，便于调试。

```bash
./scripts/package.sh 3.14 static-lean linux-x86_64
```

省略 `--distribution` 时，命令打包全部七个已配置变体。迭代时只选一个：

```bash
./scripts/package.sh 3.14 static-lean linux-x86_64 \
  --distribution runtime-nano
```

重复 `--distribution` 可选择多个。等价 CLI：

```bash
python -m snugpy_build.cli package 3.14 static-lean linux-x86_64 \
  --distribution headless --distribution runtime-nano
```

## 归档命名

```text
snugpy-<product>-cpython<python>-<target>-<profile>-<distribution>.tar.xz
```

示例：

```text
snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz
```

归档包含一个顶层目录和许可证文件。打包过程校验 CPython PSF 许可证和第三方
许可证清单都存在。

## 确定性

归档归一化所有者、权限和时间戳。暂存树和压缩器版本相同时，归档字节相同。包
元数据记录归档大小和 SHA-256。`static` 的 headless 归档与主 `dist` 归档
SHA-256 一致（`1e41986e…c941b`），这是该产物的一次跨宿主检查。

## 验证归档

```bash
tar -tJf dist/snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz | head
mkdir -p /tmp/snugpy-check
tar -xJf dist/snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz \
  -C /tmp/snugpy-check
/tmp/snugpy-check/snugpy-*/bin/python3.14 -c 'import ssl, sqlite3; print("runtime-ok")'
```

发布新目标前，对安装前缀运行 `scripts/check-abi.sh`：

```bash
./scripts/check-abi.sh out/v3.14.9/linux-x86_64/static-lean
```

## 已知元数据失败模式

在测试的代码上，`package()` 只在选中变体循环完成后才写 `package.json`。
`_smoke_extracted()` 在变体失败时抛异常，因此 `headed` 失败会中止运行，已
通过变体的元数据也会丢失。`rbh101` 因未构建 `_tkinter` 发生了这种情况。

远端审计测试了记录各变体状态并继续执行的隔离修复，但未合入。合入前，请显式
选择通过的变体：

```bash
./scripts/package.sh 3.14 size linux-x86_64 \
  --distribution headless --distribution nano
```

归档自身在烟测通过时仍然有效。缺失的是汇总元数据。

## 发布工作流

`.github/workflows/release.yml` 校验源码版本和已批准发布 profile，完整构建并
测试 `static-lean`，发布 Python 包到 PyPI，推送 Docker Hub 镜像，并创建带
归档、校验和和报告的 GitHub Release。

发布需要 PyPI 和 Docker Hub 仓库密钥。除非相同门禁已通过，不要从本地构建发布。
