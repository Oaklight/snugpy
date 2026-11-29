# SnugPy 文档（中文）

本目录是 `docs_zh` orphan 分支，包含 SnugPy 的中文 Zensical 站点。

## 本地预览

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
zensical serve
```

构建静态站点：

```bash
zensical build
```

输出写入 `site/`。

## 编辑规则

- `docs_en` 和 `docs_zh` 必须同步更新。
- 同一次改动要更新两个语言分支。
- 不要提交生成的 `site/` 或 `.cache/` 文件。
