"""Linux session health. Only explicitly selected counters enter the clipboard."""

from datetime import datetime
from pathlib import Path
import platform
import sys

from PySide6.QtCore import QTimer, Qt, qVersion
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
)
from . import persistence as db


def memory(path, field):
    try:
        for line in Path(path).read_text().splitlines():
            if line.startswith(field + ":"):
                return f"{int(line.split()[1]) // 1024} MiB"
    except (OSError, ValueError, IndexError):
        pass
    return "unavailable"


def report(w):
    app = QApplication.instance()
    jobs = sum(len(d.exports.jobs()) for d in w.documents if hasattr(d, "exports"))
    heartbeat = getattr(app, "heartbeat", None)
    from .platform_support import LINUX

    counters = []
    if LINUX:
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
        counters = [
            f"Editor memory {memory('/proc/self/status', 'VmRSS')} • peak {peak} MiB",
            f"System memory available {memory('/proc/meminfo', 'MemAvailable')}",
        ]
    return "\n".join(
        [
            f"SlideStudio 2.2.0 • {platform.system()} • {app.platformName()}",
            f"Python {sys.version.split()[0]} • Qt {qVersion()}",
            *counters,
            f"Tabs {len(w.documents)} • active and queued exports {jobs}",
            f"UI delays of 10 seconds or more this session • {getattr(heartbeat, 'count', 'unavailable')}",
        ]
    )


class Health(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.setWindowTitle("System health and recovery")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(640, 460)
        layout = QVBoxLayout(self)
        self.summary = QLabel()
        self.summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.summary)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2000)
        self.refresh()
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.copy = QPushButton("Copy system summary")
        self.copy.clicked.connect(
            lambda: QApplication.clipboard().setText(self.summary.text())
        )
        actions.addWidget(self.copy)
        exports = QPushButton("Export queue for this tab")
        exports.clicked.connect(self.queue)
        actions.addWidget(exports)
        layout.addWidget(
            QLabel("Unsaved drafts • local only, excluded from the copied summary")
        )
        self.items = QListWidget()
        layout.addWidget(self.items)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.restore = QPushButton("Open draft")
        self.restore.clicked.connect(self.open_draft)
        buttons.addWidget(self.restore)
        refresh = QPushButton("Refresh drafts")
        refresh.clicked.connect(self.scan)
        buttons.addWidget(refresh)
        from .professional import history

        versions = QPushButton("Saved versions for this tab")
        versions.clicked.connect(lambda: history(w))
        buttons.addWidget(versions)
        self.items.currentRowChanged.connect(
            lambda row: self.restore.setEnabled(row >= 0)
        )
        self.scan()

    def scan(self):
        self.items.clear()
        self.restore.setEnabled(False)
        self.roots = []
        for root in db.pending():
            try:
                path, data = db.recoverable(root)
                date = datetime.fromtimestamp(path.stat().st_mtime).strftime(
                    "%Y-%m-%d %H:%M"
                )
            except (OSError, ValueError):
                continue
            self.roots.append(root)
            state = "previous autosave" if path.name == "previous.json" else "latest"
            self.items.addItem(
                f"{date} • {len(data['slides'])} slides • {state}\n{root}"
            )
        if not self.roots:
            self.items.addItem("No pending drafts")
            self.items.item(0).setFlags(Qt.NoItemFlags)

    def open_draft(self):
        from .professional import restore_draft

        row = self.items.currentRow()
        if 0 <= row < len(self.roots):
            w, root = self.parent(), self.roots[row]
            self.close()
            restore_draft(w, root)

    def refresh(self):
        self.summary.setText(report(self.parent()))

    def queue(self):
        from .queue_ui import queue

        window = queue(self.parent())
        window.show()
        window.raise_()
        window.activateWindow()


def show_health(w):
    window = w.findChild(Health) or Health(w)
    window.show()
    window.raise_()
    window.activateWindow()
