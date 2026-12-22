"""One foreground editor with sequential background export workers."""

from copy import deepcopy
from pathlib import Path
from PySide6.QtCore import QElapsedTimer, QTimer, Slot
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
from .platform_support import LINUX


def duration_text(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:02d}:{seconds:02d}"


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
        self.close_after_cancel = None
        self.clock = QElapsedTimer()
        self.pause_started = None
        self.paused_ms = 0
        self.samples = None
        self.frame_count = 0
        self.phase = ""
        self.cancelling = False
        self.setWindowTitle("Export queue")
        self.resize(710, 360)
        layout = QVBoxLayout(self)
        self.summary = QLabel()
        layout.addWidget(self.summary)
        self.timing = QLabel()
        layout.addWidget(self.timing)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.update_timing)
        self.tree = QTreeWidget()
        self.tree.setAccessibleName("Export jobs")
        self.tree.setHeaderLabels(["Destination", "Resolution", "Status", "Elapsed"])
        self.tree.setRootIsDecorated(False)
        self.tree.setColumnWidth(0, 280)
        self.tree.setColumnWidth(1, 100)
        self.tree.setColumnWidth(2, 205)
        layout.addWidget(self.tree)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.pause = QPushButton("Pause after current")
        self.pause.setCheckable(True)
        self.pause.toggled.connect(self.advance)
        controls.addWidget(self.pause)
        self.pause_current = QPushButton("Pause export")
        self.pause_current.clicked.connect(self.toggle_active)
        self.pause_current.setVisible(LINUX)
        controls.addWidget(self.pause_current)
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
        if self.close_after_cancel is not None:
            return self.w.error("Wait for the current export cancellation.")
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
        if self.active and not self.cancelling:
            self.cancelling = True
            self.w.job.requestInterruption()
            self.update_status()
            self.update_timing()

    def toggle_active(self):
        if not self.active or self.cancelling:
            return
        if not self.w.job.set_paused(self.pause_started is None):
            return
        now = self.clock.elapsed()
        if self.pause_started is None:
            self.pause_started = now
        else:
            self.paused_ms += now - self.pause_started
            self.pause_started = None
        self.update_status()
        self.update_timing()

    def active_ms(self):
        end = self.clock.elapsed() if self.pause_started is None else self.pause_started
        return end - self.paused_ms

    @Slot()
    def update_timing(self):
        if not self.active:
            self.timing.hide()
            return
        elapsed = self.active_ms() / 1000
        text = f"Elapsed {duration_text(elapsed)}"
        if self.samples and self.pause_started is None and not self.cancelling:
            (first_ms, first_frame), (last_ms, last_frame) = self.samples
            delta_ms = last_ms - first_ms
            remaining_frames = self.bar.maximum() - last_frame
            if delta_ms >= 1000 and last_frame > first_frame and remaining_frames > 1:
                seconds = remaining_frames * delta_ms / (1000 * (last_frame - first_frame))
                text += f"   •   About {duration_text(max(1, round(seconds)))} remaining"
        self.active[0].setText(3, duration_text(elapsed))
        self.timing.setText(text)
        self.timing.show()

    def cancel_and_close(self, close):
        if self.close_after_cancel is not None:
            return
        self.close_after_cancel = close
        for row, *_ in self.waiting:
            row.setText(2, "Cancelled")
        self.waiting.clear()
        self.interrupt()
        self.advance()

    def finish_close(self):
        close = self.close_after_cancel
        self.close_after_cancel = None
        if close is not None:
            close()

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
            self.clock.start()
            self.pause_started = None
            self.paused_ms = 0
            self.samples = None
            self.frame_count = 0
            self.phase = "Preparing"
            self.cancelling = False
            self.timer.start()
            self.bar.setRange(0, sum(s["frames"] for s in data["slides"]))
            self.bar.setValue(0)
            job = self.w.job = Job(data, root, path, height, mode=mode)
            job.progress.connect(self.progress)
            job.status.connect(self.status)
            job.finished.connect(self.job_finished)
            job.start()
        self.update_status()
        self.update_timing()
        self.bar.setVisible(bool(self.active))
        self.stop.setVisible(bool(self.active))
        self.open_queue.setVisible(bool(self.jobs()))
        self.open_queue.setText(f"Export queue ({len(self.jobs())})")
        if self.close_after_cancel is not None and not self.jobs():
            QTimer.singleShot(0, self, self.finish_close)

    def update_status(self):
        self.pause_current.setEnabled(bool(self.active and not self.cancelling))
        self.pause_current.setText("Resume export" if self.pause_started is not None else "Pause export")
        if self.active:
            if self.cancelling:
                state = "Cancelling"
            elif self.pause_started is not None:
                state = "Export paused"
            else:
                state = self.phase
            self.bar.setFormat(state + "  %p%")
            self.active[0].setText(2, self.bar.text())
        else:
            state = "Queue paused" if self.pause.isChecked() else "Ready"
        self.summary.setText(f"{state}    •    {len(self.waiting)} waiting")

    @Slot(str)
    def status(self, text):
        self.phase = text
        self.update_status()

    @Slot(int)
    def progress(self, value):
        if value < self.frame_count:
            self.samples = None
        if value > 0 and (not self.samples or value > self.frame_count):
            sample = (self.active_ms(), value)
            self.samples = (self.samples[0] if self.samples else sample, sample)
        self.frame_count = value
        maximum = max(1, self.bar.maximum())
        if value * 100 // maximum != self.bar.value() * 100 // maximum:
            self.bar.setValue(value)
            self.update_status()

    @Slot()
    def job_finished(self):
        job = self.w.job
        row, path, *_ = self.active
        self.timer.stop()
        row.setText(3, duration_text(self.active_ms() / 1000))
        self.pause_started = None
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
