# Markdown Generator

A standalone desktop app for creating Markdown files from reusable Jinja2 templates.

## Run on Linux (CachyOS / Arch)

```bash
cd MarkdownGenerator
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

If PySide6 installation fails on your system, check that your Python version is supported by the installed PySide6 release.

## How it works

- Create templates from the left sidebar.
- Write Markdown in the editor.
- Use Jinja2 variables such as `{{ title }}` and `{{ description }}`.
- The app detects variables and creates matching input fields.
- `{{ date }}` is filled automatically.
- Choose an output folder and filename, then generate the `.md` file.

## Notes

This is the first MVP. It writes files to a folder you choose; it does not modify an Obsidian Vault unless you choose that folder as the output directory.
