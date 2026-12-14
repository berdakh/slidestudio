"""Review local diagnostics without reading project media or raw process output."""

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from . import diagnostic_log as log
from .persistence import atomic_text


class LogViewer(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.setWindowTitle("Error logs")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(910, 520)
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.level = QComboBox()
        self.level.addItems(["Errors and warnings", "Errors", "Warnings", "All events"])
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by date, feature or error…")
        row.addWidget(self.level)
        row.addWidget(self.search, 1)
        row.addWidget(QPushButton("Refresh", clicked=self.refresh))
        self.events = QPlainTextEdit()
        self.events.setReadOnly(True)
        self.events.setAccessibleName("Local error history")
        layout.addWidget(self.events)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        layout.addLayout(row)
        row.addWidget(QPushButton("Open log folder", clicked=self.open_folder))
        row.addStretch()
        self.copy = QPushButton("Copy shown", clicked=self.copy_report)
        self.save = QPushButton("Save report…", clicked=self.save_report)
        row.addWidget(self.copy)
        row.addWidget(self.save)
        row.addWidget(QPushButton("Close", clicked=self.close))
        self.level.currentIndexChanged.connect(self.filter)
        self.search.textChanged.connect(self.filter)
        self.refresh()

    def refresh(self):
        self.rows = log.history()
        self.filter()

    def filter(self):
        levels = (
            ("ERROR", "WARNING"),
            ("ERROR",),
            ("WARNING",),
            ("ERROR", "WARNING", "INFO"),
        )[self.level.currentIndex()]
        query = self.search.text().casefold()
        rows = [
            r
            for r in self.rows
            if r.split(" | ", 2)[1] in levels and query in r.casefold()
        ]
        self.events.setPlainText("\n\n".join(rows))
        self.events.setPlaceholderText(
            "No matching events. Choose All events to see session starts."
        )
        self.copy.setEnabled(bool(rows))
        self.save.setEnabled(bool(rows))
        status = f"{len(rows)} events • Newest first • Local time • Reports include only the entries shown."
        if not log.available():
            status += " Logging unavailable. Check folder permissions and free space."
        self.status.setText(status)

    def open_folder(self):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(log.folder()))):
            self.status.setText("Could not open " + str(log.folder()))

    def copy_report(self):
        QApplication.clipboard().setText(self.events.toPlainText())
        self.status.setText("Shown events copied to the clipboard.")

    def save_report(self):
        from pathlib import Path

        name, _ = QFileDialog.getSaveFileName(
            self, "Save error report", "SlideStudio-errors.txt", "Text (*.txt)"
        )
        if not name:
            return
        try:
            path = Path(name)
            if path.resolve().is_relative_to(log.folder().resolve()):
                self.status.setText(
                    "Choose a location outside the application log folder."
                )
                return
            atomic_text(path, self.events.toPlainText() + "\n")
            self.status.setText("Report saved.")
        except (OSError, ValueError) as exc:
            self.status.setText("Could not save report. " + log.describe(exc))


def show_logs(w):
    dialog = w.findChild(LogViewer) or LogViewer(w)
    dialog.refresh()
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
