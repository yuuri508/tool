import json
from pathlib import Path

class TemplateManager:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.templates_dir = self.root / "templates"
        self.templates_dir.mkdir(parents=True, exist_ok=True)

    def list_templates(self):
        return sorted(self.templates_dir.glob("*.md"))

    def read(self, path: Path) -> str:
        return Path(path).read_text(encoding="utf-8")

    def save(self, name: str, content: str) -> Path:
        safe = "".join(c for c in name.strip() if c.isalnum() or c in "-_ ").strip()
        if not safe:
            raise ValueError("Template name is empty or invalid.")
        path = self.templates_dir / f"{safe.replace(' ', '_')}.md"
        path.write_text(content, encoding="utf-8")
        return path

    def create(self, name: str) -> Path:
        return self.save(name, "# {{ title }}\n\nCreated: {{ date }}\n\n{{ content }}\n")
