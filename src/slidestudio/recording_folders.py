"""Allocate dated project folders and manage backup preferences."""

import re
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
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
BACKUP_MINUTES = "projects/backupMinutes"


def default_parent():
    documents = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
    return (Path(documents) if documents else Path.home() / "Documents") / "SlideStudio"


def parent_path(settings=None):
    chosen = settings.value(PARENT, "") if settings is not None else ""
    return Path(chosen or default_parent()).expanduser()


def project_directory(settings=None):
    parent = parent_path(settings)
    if not parent.is_absolute():
        raise ValueError("Choose an absolute projects folder in Settings.")
    parent.mkdir(parents=True, exist_ok=True)
    return parent


def backup_minutes(settings):
    minutes = settings.value(BACKUP_MINUTES, 5, type=int)
    return minutes if minutes in (5, 10) else 5


def selected_project_folder(parent, selection, title):
    folder = Path(selection)
    return allocate(parent, title) if folder.resolve() == parent.resolve() else folder


def allocate(parent, title):
    if not parent.is_absolute():
        raise ValueError(
            "Choose an absolute folder path in Settings → Projects and backups."
        )
    parent.mkdir(parents=True, exist_ok=True)
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", title).strip(" .")[:40] or "Lecture"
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
        return w.save(choose_parent=True)
    parent = parent_path(w.workspace)
    if parent.resolve().is_relative_to((w.root / "assets").resolve()):
        raise ValueError("Choose a recording location outside the draft assets folder.")
    folder = allocate(parent, w.data["title"])
    return w.save(destination=folder)


class FolderSettings(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.setWindowTitle("Projects and backups")
        self.resize(600, 250)
        self.settings = w.workspace
        self.editor = w
        layout = QVBoxLayout(self)
        self.auto = QCheckBox("Automatically create a project folder when recording")
        self.auto.setChecked(self.settings.value(AUTO, True, type=bool))
        layout.addWidget(self.auto)
        note = QLabel(
            "The first save creates a dated folder. Turn this off to choose a parent folder when starting a recording in a new project."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addWidget(QLabel("Default projects folder"))
        row = QHBoxLayout()
        self.path = QLineEdit(str(parent_path(self.settings)))
        self.path.setAccessibleName("Default projects folder")
        row.addWidget(self.path)
        browse = QPushButton("Browse…", clicked=self.browse)
        reset = QPushButton(
            "Use default", clicked=lambda: self.path.setText(str(default_parent()))
        )
        for button in (browse, reset):
            button.setAutoDefault(False)
            row.addWidget(button)
        layout.addLayout(row)
        backup_row = QHBoxLayout()
        backup_row.addWidget(QLabel("Automatic project versions"))
        self.interval = QComboBox()
        self.interval.addItem("Every 5 minutes", 5)
        self.interval.addItem("Every 10 minutes", 10)
        self.interval.setCurrentIndex(self.interval.findData(backup_minutes(self.settings)))
        backup_row.addWidget(self.interval)
        layout.addLayout(backup_row)
        self.message = QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        projects = buttons.addButton("Open projects folder", QDialogButtonBox.ActionRole)
        projects.clicked.connect(self.open_projects)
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

    def open_projects(self):
        try:
            folder = project_directory(self.settings)
        except (OSError, ValueError) as exc:
            self.message.setText(str(exc))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def accept(self):
        try:
            path = Path(self.path.text().strip()).expanduser()
            if not path.is_absolute() or (path.exists() and not path.is_dir()):
                raise ValueError("Choose a folder using an absolute path.")
            path.mkdir(parents=True, exist_ok=True)
        except (OSError, RuntimeError, ValueError) as exc:
            self.message.setText(str(exc))
            return
        self.settings.setValue(PARENT, str(path))
        self.settings.setValue(AUTO, self.auto.isChecked())
        interval = self.interval.currentData()
        self.settings.setValue(BACKUP_MINUTES, interval)
        for document in self.editor.documents:
            document.version_timer.setInterval(interval * 60_000)
        super().accept()
