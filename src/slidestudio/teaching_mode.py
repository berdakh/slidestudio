"""Full-screen slide teaching with per-slide microphone and timed annotations."""

from subprocess import SubprocessError

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from . import capture


TAKE_ERRORS = (OSError, ValueError, RuntimeError, SubprocessError)


class Teaching(capture.Recorder):
    teaching = True

    def __init__(self, w, options):
        super().__init__(w, options, voice_only=True)
        self.step = 0
        self.base = 0
        self.delay.setValue(0)
        self.setWindowTitle("Teaching Mode")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 6, 8, 8)
        self.status.setStyleSheet("font-size: 15px; font-weight: bold; padding: 4px")
        self.status.setWordWrap(True)
        self.ready_text = (
            "Ready • Record saves your voice and pen on this slide."
            if options["Audio"]
            else "No microphone detected • Pen and spotlight are available."
        )
        self.status.setText(self.ready_text)
        head = QHBoxLayout()
        self.position = QLabel()
        head.addWidget(self.position)
        head.addWidget(self.status, 1)
        self.level.setFixedWidth(125)
        head.addWidget(self.level)
        head.addWidget(self.boxes["Audio"])
        outer.addLayout(head)
        outer.addWidget(self.pad, 1)
        self.pad.drawing.smart.setChecked(w.drawing.smart.isChecked())
        self.pad.drawing.colors.update(w.drawing.colors)
        self.pad.drawing.widths.update(w.drawing.widths)
        self.pad.drawing.pressure.setChecked(w.drawing.pressure.isChecked())
        panel = QFrame()
        panel.setObjectName("teachBar")
        panel.setStyleSheet(
            "QFrame#teachBar {border:1px solid #737373; border-radius:10px;}"
        )
        outer.addWidget(panel, 0, Qt.AlignHCenter)
        row = QHBoxLayout(panel)
        row.setContentsMargins(8, 6, 8, 6)
        row.setSpacing(4)

        def button(label, fn):
            b = QPushButton(label)
            b.setAutoDefault(False)
            b.clicked.connect(lambda: fn())
            row.addWidget(b)
            return b

        self.prev = button("◀", lambda: self.move_slide(-1))
        self.prev.setToolTip("Previous slide • Saves an active take before switching")
        self.next = button("▶", lambda: self.move_slide(1))
        self.next.setToolTip("Next slide • Saves an active take before switching")
        for name, action in self.pad.drawing.actions.items():
            b = button(name, action.trigger)
            b.setCheckable(True)
            b.setChecked(action.isChecked())
            action.toggled.connect(b.setChecked)
            b.setToolTip(action.toolTip())
            b.clicked.connect(lambda _, a=action, btn=b: btn.setChecked(a.isChecked()))
        button("Ink", lambda: None).setMenu(self.pad.drawing.menu)
        self.startButton.setText("● Record")
        self.stopButton.setText("Finish")
        for b in (self.startButton, self.pauseButton, self.stopButton):
            b.setAutoDefault(False)
            row.addWidget(b)
        button("Exit", self.reject)
        for key, delta in [("Right", 1), ("Left", -1)]:
            QShortcut(
                QKeySequence(key), self, activated=lambda d=delta: self.move_slide(d)
            )
        self.refresh_slide()
        self.setWindowState(self.windowState() | Qt.WindowFullScreen)

    def move_slide(self, step):
        if self.state not in (
            "idle",
            "recording",
            "paused",
        ) or not 0 <= self.w.i + step < len(self.w.slides):
            return
        if self.state == "idle":
            self.switch_slide(step)
        else:
            self.step = step
            self.finish()

    def refresh_slide(self):
        w = self.w
        self.position.setText(f"Slide {w.i + 1} / {len(w.slides)}")
        self.prev.setEnabled(w.i > 0)
        self.next.setEnabled(w.i + 1 < len(w.slides))
        self.prompt.setPlainText(w.s.get("notes", ""))
        self.pad.update()

    def switch_slide(self, step):
        self.pad.drawing.finish()
        w = self.w
        target = w.i + step
        w.nav.setCurrentRow(target)
        if w.i != target:
            w.select(target)
        self.refresh_slide()

    def accept(self):
        try:
            if self.segments:
                capture.insert_segments(
                    self.w,
                    self.segments,
                    self.base,
                    self.corner.currentText(),
                    self.inks,
                    teaching=True,
                )
        except TAKE_ERRORS as exc:
            self.error = str(exc)
            self.done(self.DialogCode.Rejected)
            return

        if not self.step:
            super().accept()
            return

        step, self.step = self.step, 0
        self.state = "idle"
        self.elapsed = 0
        self.segments.clear()
        self.ink.clear()
        self.inks.clear()
        for box in self.boxes.values():
            box.setEnabled(True)
        self.checkButton.setEnabled(True)
        self.startButton.setEnabled(bool(self.options["Audio"]))
        self.pauseButton.setText("Pause")
        self.pauseButton.setEnabled(False)
        self.stopButton.setEnabled(False)
        self.level.setValue(0)
        self.status.setText(self.ready_text)
        self.switch_slide(step)

    def end(self, action, error=""):
        self.pad.drawing.finish()
        super().end(action, error)

    def reject(self):
        if self.state == "finalizing":
            return
        if (self.session or self.segments) and (
            QMessageBox.question(
                self,
                "Exit teaching mode",
                "Exit without inserting this take? Choose No and click Finish to keep it on the slide.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        super().reject()


def teach(w):
    w.stop()
    w.drawing.choose("Select")
    try:
        options = capture.devices("", voice_only=True)
        w.seek(0)
        panel = Teaching(w, options)
        drawing = panel.pad.drawing
        drawing.choose("Pen")
        try:
            if not panel.exec() and panel.error:
                w.error(panel.error + "\nTakes remain in " + str(w.root / "recordings"))
        finally:
            w.drawing.smart.setChecked(drawing.smart.isChecked())
            w.drawing.colors.update(drawing.colors)
            w.drawing.widths.update(drawing.widths)
            w.drawing.pressure.setChecked(drawing.pressure.isChecked())
            panel.deleteLater()
    except TAKE_ERRORS as exc:
        w.error(str(exc))
