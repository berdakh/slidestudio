"""Desktop setup with a read-only inventory and explicit authorization for changes."""

import json
import math
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from . import setup_engine


def clock(seconds):
    m, s = divmod(int(seconds), 60)
    return f"{m:02d}:{s:02d}"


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
        self.activity = QLabel()
        self.activity.setTextFormat(Qt.PlainText)
        self.activity.setWordWrap(True)
        self.activity.setStyleSheet("font-weight: bold")
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Current setup file")
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(10)
        self.progress.setStyleSheet(
            "QProgressBar {border:0; border-radius:5px; background:rgba(128,128,128,70)} QProgressBar::chunk {background:#36bd98; border-radius:5px}"
        )
        self.stats = QLabel()
        self.stats.setWordWrap(True)
        for widget in (self.activity, self.progress, self.stats):
            layout.addWidget(widget)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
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
        self.consume(bytes(self.job.readAllStandardOutput()))

    def consume(self, data):
        self.pending += data
        lines = self.pending.split(b"\n")
        self.pending = lines.pop()
        for raw in lines:
            line = raw.decode(errors="replace").rstrip()
            if line.startswith(setup_engine.PROGRESS):
                try:
                    self.transfer(*json.loads(line[len(setup_engine.PROGRESS) :]))
                except (ValueError, TypeError, OverflowError):
                    self.log.appendPlainText("Progress update unavailable")
                continue
            if line.startswith("› "):
                self.stage = line[2:]
                for index, group in enumerate(setup_engine.ORDER, 1):
                    if self.stage in (group + " files", group + " test"):
                        self.stage = (
                            f"{index}/{len(setup_engine.ORDER)}   ·   {self.stage}"
                        )
                        break
                self.busy(self.stage)
            elif line.startswith(("PASS •", "FAILED •")):
                self.busy("Preparing next step…")
            self.log.appendPlainText(line)

    def busy(self, label):
        self.active_file = None
        self.progress.setRange(0, 0)
        self.activity.setText(label)
        self.tick()

    def transfer(self, stage, file, index, count, done, total):
        label = f"{self.stage}   ·   File {index} of {count}   ·   {stage} {file}"
        if stage != "Downloading":
            self.busy(label)
            return
        now = time.monotonic()
        if self.active_file != file or done < self.done:
            self.active_file = file
            self.last_change = self.start_file = now
            self.done = 0
            self.progress.setRange(0, 0)
        if done != self.done:
            self.last_change = now
        self.done, self.total = done, total
        self.activity.setText(label)
        if total and done <= total:
            self.progress.setRange(0, 1000)
            self.progress.setValue(done * 1000 // total)
        else:
            self.progress.setRange(0, 0)
        self.tick()

    def tick(self):
        now = time.monotonic()
        info = []
        if self.active_file:
            amount = f"{self.done / 1048576:,.1f} MiB"
            known = self.total and self.total >= self.done
            if known:
                amount += f" of {self.total / 1048576:,.1f} MiB  ({self.done * 100 // self.total}%)"
            info.append(amount)
            idle = int(now - self.last_change)
            if idle >= 15:
                info.append(f"No new data for {idle} s. Check your connection.")
            elif self.done and now - self.start_file >= 1:
                rate = self.done / (now - self.start_file)
                info.append(
                    f"{rate / 1048576:.2f} MiB/s"
                    if rate >= 1048576
                    else f"{rate / 1024:.1f} KiB/s"
                )
                if known and self.total > self.done:
                    info.append(
                        "File ETA " + clock(math.ceil((self.total - self.done) / rate))
                    )
            elif not self.done:
                info.append("Connecting…")
        info.append("Elapsed " + clock(now - self.started))
        self.stats.setText("    ·    ".join(info))
        if self.exit_button.isEnabled():
            self.exit_button.setText(
                "Stop download" if self.active_file else "Stop after step"
            )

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
        self.pending = b""
        self.stage = "Setup"
        self.started = time.monotonic()
        self.busy("Starting setup…")
        self.timer.start(1000)
        self.progress.show()
        self.log.clear()
        self.status.setText(
            {
                "scan": "Scanning hardware and dependencies…",
                "install": "File estimates exclude later downloads and tests. Verified files are kept.",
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
        if self.pending:
            self.consume(b"\n")
        self.timer.stop()
        self.progress.hide()
        self.activity.setText(
            "Setup stopped" if code == 2 and self.stop.exists() else "Setup finished"
        )
        self.stats.setText("Elapsed " + clock(time.monotonic() - self.started))
        for b in self.actions:
            b.setEnabled(True)
        self.exit_button.setEnabled(True)
        self.exit_button.setText("Close")
        if code == 2 and self.stop.exists():
            self.status.setText(
                "Stopped. Verified files are kept. Run setup again to retry incomplete files."
            )
        elif code or self.job.exitStatus() == QProcess.CrashExit:
            from .diagnostic_log import failure

            failure("GPU and AI setup • Check the setup report", code=code)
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
            self.status.setText(
                "Stopping download…"
                if self.active_file
                else "Stopping after the current step finishes…"
            )
            self.exit_button.setEnabled(False)
            return
        super().reject()


def show_setup(w):
    dialog = Setup(w)
    dialog.exec()
    dialog.temp.cleanup()
    dialog.deleteLater()
