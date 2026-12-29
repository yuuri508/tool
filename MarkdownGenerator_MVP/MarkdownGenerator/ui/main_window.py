from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QListWidget, QLabel,
    QPushButton, QPlainTextEdit, QLineEdit, QFileDialog, QMessageBox,
    QFormLayout, QScrollArea, QSplitter, QFrame
)
from core.template_manager import TemplateManager
from core.renderer import TemplateRenderer
from core.generator import MarkdownGenerator

APP_ROOT = Path(__file__).resolve().parents[1]

STYLE = '''
QWidget { background: #11131a; color: #e6e8ef; font-family: Inter, sans-serif; font-size: 13px; }
QFrame#Sidebar { background: #171a23; border: 1px solid #272b38; border-radius: 12px; }
QLabel#Title { font-size: 22px; font-weight: 700; }
QLabel#Muted { color: #9299aa; }
QListWidget, QPlainTextEdit, QLineEdit { background: #191d27; border: 1px solid #303646; border-radius: 8px; padding: 8px; selection-background-color: #5965d8; }
QListWidget::item { padding: 9px; border-radius: 6px; }
QListWidget::item:selected { background: #30365b; }
QPushButton { background: #292f40; border: 1px solid #3a4257; border-radius: 8px; padding: 9px 13px; }
QPushButton:hover { background: #363e55; }
QPushButton#Primary { background: #6875e5; border: 0; color: white; font-weight: 600; }
QPushButton#Primary:hover { background: #7884f2; }
QLineEdit { min-height: 22px; }
'''

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Markdown Generator")
        self.resize(1180, 760)
        self.setMinimumSize(900, 600)
        self.setStyleSheet(STYLE)

        self.manager = TemplateManager(APP_ROOT)
        self.renderer = TemplateRenderer()
        self.generator = MarkdownGenerator()
        self.current_path = None
        self.value_inputs = {}

        self._build_ui()
        self._refresh_templates()
        self._load_first_template()

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(14)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(245)
        side = QVBoxLayout(sidebar)
        brand = QLabel("✦  Markdown Generator")
        brand.setStyleSheet("font-size: 16px; font-weight: 700; padding: 8px 2px;")
        side.addWidget(brand)
        side.addWidget(QLabel("YOUR TEMPLATES"))
        self.template_list = QListWidget()
        self.template_list.currentItemChanged.connect(self._select_template)
        side.addWidget(self.template_list, 1)
        new_btn = QPushButton("+  New template")
        new_btn.clicked.connect(self._new_template)
        side.addWidget(new_btn)
        outer.addWidget(sidebar)

        main = QVBoxLayout()
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title = QLabel("Workspace")
        title.setObjectName("Title")
        subtitle = QLabel("Build reusable Markdown documents from your own templates.")
        subtitle.setObjectName("Muted")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header.addLayout(title_col)
        header.addStretch()
        self.save_btn = QPushButton("Save template")
        self.save_btn.clicked.connect(self._save_template)
        header.addWidget(self.save_btn)
        main.addLayout(header)

        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 8, 8, 0)
        left_layout.addWidget(QLabel("TEMPLATE EDITOR"))
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Write Markdown with Jinja variables, e.g. {{ title }}")
        self.editor.textChanged.connect(self._refresh_form)
        left_layout.addWidget(self.editor, 1)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(8, 8, 0, 0)
        right_layout.addWidget(QLabel("FILL IN DETAILS"))
        self.form_scroll = QScrollArea()
        self.form_scroll.setWidgetResizable(True)
        self.form_scroll.setFrameShape(QFrame.NoFrame)
        self.form_widget = QWidget()
        self.form_layout = QFormLayout(self.form_widget)
        self.form_layout.setContentsMargins(4, 8, 4, 8)
        self.form_scroll.setWidget(self.form_widget)
        right_layout.addWidget(self.form_scroll, 1)
        right_layout.addWidget(QLabel("OUTPUT FOLDER"))
        folder_row = QHBoxLayout()
        self.output_dir = QLineEdit(str(Path.home() / "Documents" / "Markdown"))
        browse = QPushButton("Browse")
        browse.clicked.connect(self._browse_folder)
        folder_row.addWidget(self.output_dir, 1)
        folder_row.addWidget(browse)
        right_layout.addLayout(folder_row)
        right_layout.addWidget(QLabel("OUTPUT FILENAME"))
        self.filename = QLineEdit("new-note")
        right_layout.addWidget(self.filename)
        self.generate_btn = QPushButton("Generate Markdown  →")
        self.generate_btn.setObjectName("Primary")
        self.generate_btn.clicked.connect(self._generate)
        right_layout.addWidget(self.generate_btn)

        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([620, 420])
        main.addWidget(split, 1)
        outer.addLayout(main, 1)

    def _refresh_templates(self):
        self.template_list.blockSignals(True)
        self.template_list.clear()
        for path in self.manager.list_templates():
            self.template_list.addItem(path.stem)
        self.template_list.blockSignals(False)

    def _load_first_template(self):
        if self.template_list.count():
            self.template_list.setCurrentRow(0)
        else:
            path = self.manager.create("Basic Note")
            self._refresh_templates()
            self.template_list.setCurrentRow(0)

    def _select_template(self, current, previous=None):
        if not current:
            return
        path = self.manager.templates_dir / f"{current.text()}.md"
        self.current_path = path
        self.editor.blockSignals(True)
        self.editor.setPlainText(self.manager.read(path))
        self.editor.blockSignals(False)
        self.filename.setText(current.text().lower().replace(" ", "-"))
        self._refresh_form()

    def _new_template(self):
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, "New template", "Template name:")
        if not ok or not name.strip():
            return
        try:
            path = self.manager.create(name)
            self._refresh_templates()
            matches = self.template_list.findItems(path.stem, Qt.MatchExactly)
            if matches:
                self.template_list.setCurrentItem(matches[0])
        except Exception as exc:
            QMessageBox.warning(self, "Could not create template", str(exc))

    def _save_template(self):
        if not self.current_path:
            return
        try:
            path = self.manager.save(self.current_path.stem, self.editor.toPlainText())
            self.statusBar().showMessage(f"Saved {path.name}", 3000)
            self._refresh_form()
        except Exception as exc:
            QMessageBox.warning(self, "Save failed", str(exc))

    def _clear_form(self):
        while self.form_layout.rowCount():
            self.form_layout.removeRow(0)
        self.value_inputs.clear()

    def _refresh_form(self):
        try:
            variables = [v for v in self.renderer.variables(self.editor.toPlainText()) if v != "date"]
        except Exception:
            return
        # Do not rebuild fields on every keystroke: preserve focus and entered values.
        if set(variables) == set(self.value_inputs):
            return
        old_values = {key: field.text() for key, field in self.value_inputs.items()}
        self._clear_form()
        for variable in variables:
            field = QLineEdit()
            field.setPlaceholderText(f"Enter {variable}...")
            field.setText(old_values.get(variable, ""))
            field.textChanged.connect(self._update_preview_status)
            self.form_layout.addRow(variable.replace("_", " ").title(), field)
            self.value_inputs[variable] = field

    def _update_preview_status(self):
        self.statusBar().showMessage("Input updated — ready to generate.", 1500)

    def _browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose output folder", self.output_dir.text())
        if folder:
            self.output_dir.setText(folder)

    def _generate(self):
        try:
            values = {key: field.text() for key, field in self.value_inputs.items()}
            target = self.generator.generate(
                self.editor.toPlainText(), values,
                self.output_dir.text(), self.filename.text()
            )
            QMessageBox.information(self, "Markdown created", f"Your file was created:\n{target}")
            self.statusBar().showMessage(f"Generated {target.name}", 4000)
        except Exception as exc:
            QMessageBox.warning(self, "Generation failed", str(exc))
