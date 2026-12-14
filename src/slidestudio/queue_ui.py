"""One foreground editor with sequential background export workers."""

from copy import deepcopy
from pathlib import Path
from PySide6.QtCore import Slot
from PySide6.QtWidgets import (
    QDialog,
    QTreeWidget,
    QTreeWidgetItem,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
)
from .export import Job


def queue(w):
    if not hasattr(w, "exports"):
        w.exports = ExportQueue(w)
    return w.exports


class ExportQueue(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.waiting = []
        self.active = None
        self.setWindowTitle("Export queue")
        self.resize(710, 360)
        layout = QVBoxLayout(self)
        self.summary = QLabel()
        layout.addWidget(self.summary)
        self.tree = QTreeWidget()
        self.tree.setAccessibleName("Export jobs")
        self.tree.setHeaderLabels(["Destination", "Resolution", "Status"])
        self.tree.setRootIsDecorated(False)
        self.tree.setColumnWidth(0, 280)
        self.tree.setColumnWidth(1, 120)
        layout.addWidget(self.tree)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.pause = QPushButton("Pause after current")
        self.pause.setCheckable(True)
        self.pause.toggled.connect(self.advance)
        controls.addWidget(self.pause)
        for label, fn in [
            ("Cancel selected", self.cancel),
            ("Clear finished", self.clear),
            ("Hide", self.hide),
        ]:
            button = QPushButton(label)
            controls.addWidget(button)
            button.clicked.connect(fn)
        self.bar = QProgressBar(w)
        self.bar.setAccessibleName("Current export progress")
        self.open_queue = QPushButton("Export queue", w)
        self.open_queue.clicked.connect(self.show)
        self.stop = QPushButton("Cancel export", w)
        self.stop.clicked.connect(self.interrupt)
        for widget in (self.bar, self.open_queue, self.stop):
            w.statusBar().addPermanentWidget(widget)
        self.advance()

    def add(self, data, path, height):
        path = Path(path).absolute()
        if any(path.resolve() == item[1].resolve() for item in self.jobs()):
            return self.w.error("This destination is already queued.")
        if path.exists() and (not path.is_dir() or any(path.iterdir())):
            return self.w.error("Choose a new file or an empty directory.")
        row = QTreeWidgetItem(self.tree, [path.name, f"{height}p", "Waiting"])
        row.setToolTip(0, str(path))
        self.tree.setCurrentItem(row)
        self.waiting.append(
            (
                row,
                path,
                deepcopy(data),
                self.w.root,
                height,
                getattr(self.w, "encoder", "auto"),
            )
        )
        self.advance()

    def jobs(self):
        return ([self.active] if self.active else []) + self.waiting

    def clear(self):
        keep = [j[0] for j in self.jobs()]
        for i in reversed(range(self.tree.topLevelItemCount())):
            if self.tree.topLevelItem(i) not in keep:
                self.tree.takeTopLevelItem(i)

    def interrupt(self):
        if self.active:
            self.w.job.requestInterruption()

    def cancel(self):
        selected = self.tree.currentItem()
        if self.active and self.active[0] is selected:
            self.interrupt()
        for item in self.waiting[:]:
            if item[0] is selected:
                self.waiting.remove(item)
                selected.setText(2, "Cancelled")
        self.advance()

    @Slot()
    def advance(self):
        paused = self.pause.isChecked()
        self.pause.setText("Resume queue" if paused else "Pause after current")
        if not paused and not self.active and self.waiting:
            self.active = self.waiting.pop(0)
            row, path, data, root, height, mode = self.active
            row.setText(2, "Preparing")
            self.bar.setRange(0, sum(s["frames"] for s in data["slides"]))
            self.bar.setValue(0)
            self.bar.setFormat("Preparing  %p%")
            job = self.w.job = Job(data, root, path, height, mode=mode)
            job.progress.connect(self.progress)
            job.status.connect(self.status)
            job.finished.connect(self.done)
            job.start()
        self.summary.setText(
            f"{'Paused after current' if paused else 'Rendering' if self.active else 'Ready'}    •    {len(self.waiting)} waiting"
        )
        self.bar.setVisible(bool(self.active))
        self.stop.setVisible(bool(self.active))
        self.open_queue.setVisible(bool(self.jobs()))
        self.open_queue.setText(f"Export queue ({len(self.jobs())})")

    @Slot(str)
    def status(self, text):
        self.bar.setFormat(text + "  %p%")
        self.active[0].setText(2, text)

    @Slot(int)
    def progress(self, value):
        if (
            value * 100 // self.bar.maximum()
            != self.bar.value() * 100 // self.bar.maximum()
        ):
            self.bar.setValue(value)
            self.active[0].setText(2, self.bar.text())

    @Slot()
    def done(self):
        job = self.w.job
        row, path, *_ = self.active
        row.setText(2, job.error or "Completed")
        row.setToolTip(2, job.error or str(path))
        self.w.statusBar().showMessage(job.error or "Exported " + str(path))
        if job.error and job.error != "Cancelled":
            from .diagnostic_log import failure

            failure("Export", job.error)
            self.show()
        job.deleteLater()
        self.active = self.w.job = None
        self.advance()
