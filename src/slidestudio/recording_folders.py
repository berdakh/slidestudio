"""Allocate a new project once, when the first recording starts."""

import re
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from . import persistence as db

AUTO = "recording/autoCreate"
PARENT = "recording/projectParent"


def default_parent():
    documents = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
    return (Path(documents) if documents else Path.home() / "Documents") / "SlideStudio"


def parent_path(settings):
    return Path(settings.value(PARENT, "") or default_parent()).expanduser()


def allocate(parent, title):
    if not parent.is_absolute():
        raise ValueError(
            "Choose an absolute folder path in Settings → Recording folders."
        )
    parent.mkdir(parents=True, exist_ok=True)
    title = re.sub(r"[/\\\x00-\x1f]+", " ", title).strip(" .")[:40] or "Lecture"
    stem = f"{title} - {datetime.now():%Y-%m-%d %H-%M-%S}"
    for n in range(1, 1001):
        folder = parent / (stem if n == 1 else f"{stem} ({n})")
        try:
            folder.mkdir(mode=0o700)
        except FileExistsError:
            continue
        return folder
    raise FileExistsError("Could not allocate a unique project folder.")


def ensure_project(w):
    if w.saved:
        if not w.root.is_dir():
            raise FileNotFoundError(f"Project folder is unavailable: {w.root}")
        db.prepare(w.root)
        return True
    if not w.workspace.value(AUTO, True, type=bool):
        return w.save()
    parent = parent_path(w.workspace)
    if parent.resolve().is_relative_to((w.root / "assets").resolve()):
        raise ValueError("Choose a recording location outside the draft assets folder.")
    folder = allocate(parent, w.data["title"])
    return w.save(destination=folder)


class FolderSettings(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.setWindowTitle("Recording folders")
        self.resize(600, 250)
        self.settings = w.workspace
        layout = QVBoxLayout(self)
        self.auto = QCheckBox("Automatically create a project folder when recording")
        self.auto.setChecked(self.settings.value(AUTO, True, type=bool))
        layout.addWidget(self.auto)
        note = QLabel(
            "Your first recording saves the lecture in a dated folder. Later takes stay in that project. Turn this off to choose the folder yourself."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addWidget(QLabel("New recording projects"))
        row = QHBoxLayout()
        self.path = QLineEdit(str(parent_path(self.settings)))
        self.path.setAccessibleName("New recording projects")
        row.addWidget(self.path)
        browse = QPushButton("Browse…", clicked=self.browse)
        reset = QPushButton(
            "Use default", clicked=lambda: self.path.setText(str(default_parent()))
        )
        for button in (browse, reset):
            button.setAutoDefault(False)
            row.addWidget(button)
        layout.addLayout(row)
        for control in (self.path, browse, reset):
            self.auto.toggled.connect(control.setEnabled)
            control.setEnabled(self.auto.isChecked())
        self.message = QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        if w.saved:
            current = buttons.addButton(
                "Open current project folder", QDialogButtonBox.ActionRole
            )
            current.clicked.connect(
                lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(w.root)))
            )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def browse(self):
        name = QFileDialog.getExistingDirectory(
            self, "Choose a parent folder", self.path.text()
        )
        if name:
            self.path.setText(name)

    def accept(self):
        if self.auto.isChecked():
            try:
                path = Path(self.path.text().strip()).expanduser()
                if not path.is_absolute() or (path.exists() and not path.is_dir()):
                    raise ValueError("Choose a folder using an absolute path.")
            except (OSError, RuntimeError, ValueError) as exc:
                self.message.setText(str(exc))
                return
            self.settings.setValue(PARENT, str(path))
        self.settings.setValue(AUTO, self.auto.isChecked())
        super().accept()
