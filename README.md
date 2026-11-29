# SnugPy documentation (English)

This directory is the `docs_en` orphan branch. It contains the English
Zensical site for SnugPy.

## Local preview

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
zensical serve
```

Build the static site with:

```bash
zensical build
```

The output is written to `site/`.

## Editing rules

- Keep `docs_en` and `docs_zh` in sync.
- Update both language branches in the same task.
- Do not add generated `site/` or `.cache/` files.
