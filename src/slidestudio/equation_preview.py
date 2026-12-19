"""Debounce formula edits and keep at most one offline renderer running."""

import json
from .platform_support import worker_arguments
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QProcess, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel

from .handwriting import clean


class Preview(QLabel):
    def __init__(self, dialog, editor, latex):
        super().__init__(dialog)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("background: white; color: #282828; border-radius: 6px")
        self.setFixedHeight(96)
        self.setMinimumWidth(100)
        self.setAccessibleName("Live equation preview")
        self.editor = editor
        self.latex = latex
        self.pending = QTimer(self)
        self.pending.setSingleShot(True)
        self.pending.timeout.connect(self.launch)
        self.process = QProcess(self)
        self.process.finished.connect(self.complete)
        self.process.errorOccurred.connect(self.failed)
        self.work = None
        self.revision = 0
        editor.textChanged.connect(self.schedule)
        dialog.finished.connect(self.stop)
        self.schedule()

    def schedule(self):
        self.revision += 1
        self.pending.stop()
        if not self.editor.toPlainText().strip():
            self.setText("Equation preview")
            return
        self.setText("Updating preview…")
        self.pending.start(400)

    def launch(self):
        if self.process.state() != QProcess.NotRunning:
            self.pending.start(150)
            return
        try:
            text = clean(self.editor.toPlainText())
            self.work = TemporaryDirectory()
            path = Path(self.work.name)
            request = {"mode": "latex" if self.latex() else "math", "formula": text}
            (path / "request.json").write_text(json.dumps(request))
            self.running = self.revision
            program, arguments = worker_arguments(path)
            self.process.start(program, arguments)
        except (ValueError, OSError) as exc:
            self.setText(str(exc))
            self.cleanup()

    def cleanup(self):
        if self.work:
            self.work.cleanup()
            self.work = None

    def failed(self, error):
        if error == QProcess.FailedToStart:
            self.setText("Preview renderer unavailable")
            self.cleanup()

    def complete(self, code, status):
        self.process.readAllStandardError()
        if self.work and self.running == self.revision:
            pic = QPixmap(str(Path(self.work.name) / "formula.png"))
            if code or pic.isNull():
                self.setText("Preview unavailable. Check the equation and renderer.")
            else:
                self.setPixmap(
                    pic.scaled(
                        max(64, self.width() - 22),
                        84,
                        Qt.KeepAspectRatio,
                        Qt.SmoothTransformation,
                    )
                )
        self.cleanup()

    def stop(self):
        self.pending.stop()
        self.revision += 1
        if self.process.state() != QProcess.NotRunning:
            self.process.kill()
            self.process.waitForFinished(750)
        self.cleanup()
