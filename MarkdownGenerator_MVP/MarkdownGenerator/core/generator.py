from pathlib import Path
from .renderer import TemplateRenderer

class MarkdownGenerator:
    def __init__(self):
        self.renderer = TemplateRenderer()

    def generate(self, template_text: str, values: dict, output_dir: str, filename: str):
        rendered = self.renderer.render(template_text, values)
        folder = Path(output_dir).expanduser()
        folder.mkdir(parents=True, exist_ok=True)
        safe_name = "".join(c for c in filename.strip() if c.isalnum() or c in "-_ ").strip()
        if not safe_name:
            raise ValueError("Please enter a valid output filename.")
        target = folder / f"{safe_name}.md"
        target.write_text(rendered, encoding="utf-8")
        return target
