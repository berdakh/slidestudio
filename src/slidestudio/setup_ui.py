"""Desktop setup with a read-only inventory and explicit authorization for changes."""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QProcess, QProcessEnvironment
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from . import setup_engine


class Setup(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.resize(850, 620)
        self.setWindowTitle("GPU & AI Setup")
        self.temp = TemporaryDirectory()
        self.stop = Path(self.temp.name) / "stop"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        title = QLabel("GPU, local AI and Manim")
        title.setStyleSheet("font-size:20px;font-weight:bold")
        layout.addWidget(title)
        note = QLabel(
            "Detect your graphics hardware and test video encoding. Install all six model groups, their runtimes and Manim. Tests use generated samples and leave your projects untouched."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(3000)
        self.log.setAccessibleName("Setup report")
        layout.addWidget(self.log)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.actions = []
        for label, mode in (
            ("Scan again", "scan"),
            ("Test all", "test"),
            ("Detect, Install && Test", "install"),
        ):
            b = QPushButton(label)
            b.clicked.connect(lambda checked=False, m=mode: self.launch(m))
            self.actions.append(b)
            if mode == "install":
                b.setObjectName("primary")
            row.addWidget(b)
        row.addStretch()
        copy = QPushButton("Copy report")
        copy.clicked.connect(
            lambda: QApplication.clipboard().setText(self.log.toPlainText())
        )
        row.addWidget(copy)
        self.exit_button = QPushButton("Close")
        self.exit_button.clicked.connect(self.reject)
        row.addWidget(self.exit_button)
        self.job = QProcess(self)
        self.job.setProcessChannelMode(QProcess.MergedChannels)
        self.job.readyReadStandardOutput.connect(self.read)
        self.job.finished.connect(self.finish)
        self.job.errorOccurred.connect(self.error)
        self.launch("scan")

    def read(self):
        data = bytes(self.job.readAllStandardOutput()).decode(errors="replace")
        if data:
            self.log.appendPlainText(data.rstrip())

    def error(self, code):
        if code == QProcess.FailedToStart:
            self.log.appendPlainText(self.job.errorString())
            self.finish(1)

    def launch(self, mode):
        if self.job.state() != QProcess.NotRunning:
            return
        packages = []
        if mode == "install":
            try:
                packages = setup_engine.missing_system()
            except (OSError, subprocess.TimeoutExpired) as e:
                QMessageBox.warning(self, "Package inventory", str(e))
                return
            msg = (
                "Download missing files for Kokoro, Whisper Tiny and Small, MiniLM, MODNet and Qwen3 VL. The full model set is about 2.5 GiB, plus Python packages, Manim and temporary space. Existing files are checksum-verified.\n\n"
                "Python packages go into SlideStudio’s own environment. No GPU drivers will be changed.\n\n"
                "Missing system packages requiring desktop authorization\n"
                + (", ".join(packages) or "None")
                + "\n\nContinue with installation and tests?"
            )
            if (
                QMessageBox.question(
                    self,
                    "Install missing components?",
                    msg,
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                return
        self.mode = mode
        self.stop.unlink(missing_ok=True)
        self.log.clear()
        self.status.setText(
            {
                "scan": "Scanning hardware and dependencies…",
                "install": "Installing and testing. Large downloads can take several minutes.",
                "test": "Verifying checksums and running local tests…",
            }[mode]
        )
        for b in self.actions:
            b.setEnabled(False)
        self.exit_button.setText("Stop after step")
        env = QProcessEnvironment.systemEnvironment()
        env.insert("SLIDESTUDIO_AI", getattr(self.parent(), "ai_device", "auto"))
        self.job.setProcessEnvironment(env)
        self.job.start(
            sys.executable,
            ["-u", "-m", "slidestudio.setup_engine", mode, str(self.stop), *packages],
        )

    def finish(self, code):
        self.read()
        for b in self.actions:
            b.setEnabled(True)
        self.exit_button.setEnabled(True)
        self.exit_button.setText("Close")
        if code == 2 and self.stop.exists():
            self.status.setText("Stopped. Run setup again to resume.")
        elif code or self.job.exitStatus() == QProcess.CrashExit:
            self.status.setText("Some checks need attention. See the report above.")
        elif self.mode == "scan":
            self.status.setText(
                "Inventory complete. Choose Test all for an offline check or install missing components."
            )
        else:
            self.status.setText(
                "All tests passed."
                + (
                    " Restart SlideStudio to load new components."
                    if self.mode == "install"
                    else ""
                )
            )

    def reject(self):
        if self.job.state() != QProcess.NotRunning:
            self.stop.touch()
            self.status.setText("Stopping after the current step finishes…")
            self.exit_button.setEnabled(False)
            return
        super().reject()


def show_setup(w):
    dialog = Setup(w)
    dialog.exec()
    dialog.temp.cleanup()
    dialog.deleteLater()
