from datetime import date
from jinja2 import Environment, meta, StrictUndefined

class TemplateRenderer:
    def __init__(self):
        self.env = Environment(
            undefined=StrictUndefined,
            autoescape=False,
            keep_trailing_newline=True,
        )

    def variables(self, source: str):
        tree = self.env.parse(source)
        return sorted(meta.find_undeclared_variables(tree))

    def render(self, source: str, values: dict) -> str:
        context = {"date": date.today().isoformat(), **values}
        return self.env.from_string(source).render(**context)
