"""Personal equation sources shared across projects, outside their asset folders."""

import json

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from .equation_preview import Preview
from .handwriting import clean
from .ink_math import insert_equation

KEY = "equations/library-v1"


class Library(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.setWindowTitle("Equation Library")
        self.resize(780, 540)
        self.w = w
        self.entries = json.loads(w.workspace.value(KEY, "{}"))
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Save equations on this computer and insert independent copies into any project."
            )
        )
        row = QHBoxLayout()
        layout.addLayout(row, 1)
        self.list = QListWidget()
        row.addWidget(self.list, 1)
        right = QVBoxLayout()
        row.addLayout(right, 2)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Equation name")
        self.name.setMaxLength(100)
        self.engine = QComboBox()
        self.engine.addItems(["LaTeX", "MathText"])
        self.source = QPlainTextEdit()
        self.source.setPlaceholderText(
            "Type or paste a formula, or open this window with an equation selected."
        )
        for widget in (self.name, self.engine, self.source):
            right.addWidget(widget)
        preview = Preview(self, self.source, lambda: self.engine.currentIndex() == 0)
        self.engine.currentIndexChanged.connect(preview.schedule)
        right.addWidget(preview)
        self.status = QLabel("")
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        for label, fn in [
            ("New", self.new),
            ("Save to library", self.save),
            ("Delete saved", self.remove),
            ("Cancel", self.reject),
            ("Insert copy", self.insert),
        ]:
            b = QPushButton(label)
            b.setAutoDefault(False)
            b.clicked.connect(fn)
            buttons.addWidget(b)
        self.list.currentTextChanged.connect(self.load)
        self.refresh()
        obj = w.obj or {}
        if obj.get("formula"):
            self.source.setPlainText(obj["formula"])
            self.engine.setCurrentIndex(0 if obj.get("latex") else 1)
        elif self.entries:
            self.list.setCurrentRow(0)

    def refresh(self):
        self.list.clear()
        self.list.addItems(sorted(self.entries, key=str.casefold))

    def new(self):
        self.list.setCurrentRow(-1)
        self.name.clear()
        self.source.clear()

    def load(self, name):
        if name in self.entries:
            text, latex = self.entries[name]
            self.name.setText(name)
            self.source.setPlainText(text)
            self.engine.setCurrentIndex(0 if latex else 1)

    def persist(self):
        self.w.workspace.setValue(KEY, json.dumps(self.entries))
        self.w.workspace.sync()
        self.refresh()

    def save(self):
        name = self.name.text().strip()
        if not name:
            self.status.setText("Enter a name first.")
            return
        try:
            text = clean(self.source.toPlainText())
        except ValueError as e:
            self.status.setText(str(e))
            return
        if (
            name in self.entries
            and QMessageBox.question(
                self, "Replace saved equation", f"Replace {name} in the library?"
            )
            != QMessageBox.Yes
        ):
            return
        self.entries[name] = [text, self.engine.currentIndex() == 0]
        self.persist()
        self.list.setCurrentRow(sorted(self.entries, key=str.casefold).index(name))
        self.status.setText("Saved locally.")

    def remove(self):
        item = self.list.currentItem()
        if (
            item
            and QMessageBox.question(
                self,
                "Delete saved equation",
                f"Remove {item.text()} from this library?",
            )
            == QMessageBox.Yes
        ):
            del self.entries[item.text()]
            self.persist()
            self.new()
            self.status.setText("Removed. Project copies are unchanged.")

    def insert(self):
        try:
            text = clean(self.source.toPlainText())
        except ValueError as e:
            self.status.setText(str(e))
            return
        insert_equation(self.w, text, self.engine.currentIndex() == 0, self.accept)


def open_library(w):
    w.stop()
    dialog = Library(w)
    dialog.exec()
    dialog.deleteLater()
