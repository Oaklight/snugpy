# 打包产物

## 打包做什么

`scripts/package.sh` 复制一次安装前缀，strip 暂存树中 ELF 二进制和归档的调试符号，
然后为每个发行变体写入确定性 `tar.xz` 归档。`out/` 下的原始前缀保留符号，便于调试。

```bash
./scripts/package.sh 3.14 static-lean linux-x86_64
```

迭代时只构建一个发行变体：

```bash
./scripts/package.sh 3.14 static-lean linux-x86_64 \
  --distribution runtime-nano
```

重复 `--distribution` 可以选择多个变体。

## 归档命名

```text
snugpy-<product>-cpython<python>-<target>-<profile>-<distribution>.tar.xz
```

示例：

```text
snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz
```

归档包含一个顶层目录和许可证文件。打包会验证 CPython PSF 许可证和第三方清单都存在。

## 确定性

归档会规范化所有者、权限和时间戳。相同暂存树在相同压缩器版本下产生相同归档字节。
包元数据记录归档大小和 SHA-256。

## 验证归档

```bash
tar -tJf dist/snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz | head
mkdir -p /tmp/snugpy-check
tar -xJf dist/snugpy-0.1.0-cpython3.14.9-linux-x86_64-static-lean-runtime-nano.tar.xz \
  -C /tmp/snugpy-check
/tmp/snugpy-check/snugpy-*/bin/python3.14 -c 'import ssl, sqlite3; print("runtime-ok")'
```

发布新目标前对安装前缀运行 `scripts/check-abi.sh`：

```bash
./scripts/check-abi.sh out/v3.14.9/linux-x86_64/static-lean
```

## 发布工作流

`.github/workflows/release.yml` 验证源码版本和批准的发布 profile，构建并完整测试
`static-lean`，发布 PyPI 包，推送 Docker Hub 镜像，并创建包含归档、校验和与报告的
GitHub Release。

发布需要 PyPI 和 Docker Hub 的仓库密钥。不要在本地构建后直接发布，除非同样门槛
已经通过。
