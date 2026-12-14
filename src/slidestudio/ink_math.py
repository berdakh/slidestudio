"""Pen and mouse input for a single editable equation."""

from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from PySide6.QtCore import QEvent, QPointF, Qt, Signal
from PySide6.QtGui import QImage, QPainter, QPen, QPointingDevice, QPolygonF
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import persistence
from .assistant_ui import run
from .domain import layer
from .handwriting import clean


def visible_ink(w):
    strokes = []
    for o in w.layers:
        if (
            o["kind"] != "Ink"
            or o["tool"] != "Pen"
            or o["hidden"]
            or not o["start"] <= w.t < o["start"] + o["length"]
        ):
            continue
        points = [
            QPointF(x, y)
            for t, x, y in o["points"]
            if t <= w.t - o["start"] + o["offset"]
        ]
        if points:
            strokes.append(points)
    return strokes


class Pad(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.strokes = []
        self.active = False
        self.setMinimumSize(380, 175)
        self.setCursor(Qt.CrossCursor)
        self.setAccessibleName("Handwritten equation")

    def bounds(self):
        return (
            QPolygonF([p for line in self.strokes for p in line])
            .boundingRect()
            .adjusted(-14, -14, 14, 14)
        )

    def load(self, strokes):
        self.active = False
        self.strokes = strokes
        if strokes:
            r = self.bounds()
            scale = min(900 / r.width(), 284 / r.height())
            self.strokes = [
                [(p - r.center()) * scale + QPointF(480, 160) for p in line]
                for line in strokes
            ]
        self.update()
        self.changed.emit()

    def undo(self):
        self.active = False
        if self.strokes:
            self.strokes.pop()
            self.update()
            self.changed.emit()

    def draw(self, painter):
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(Qt.black, 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for stroke in self.strokes:
            if len(stroke) == 1:
                painter.drawPoint(stroke[0])
            else:
                painter.drawPolyline(QPolygonF(stroke))

    def snapshot(self):
        r = self.bounds()
        scale = min(3, 840 / r.width(), 420 / r.height())
        image = QImage(
            round(r.width() * scale), round(r.height() * scale), QImage.Format_RGB32
        )
        image.fill(Qt.white)
        with QPainter(image) as painter:
            painter.scale(scale, scale)
            painter.translate(-r.topLeft())
            self.draw(painter)
        return image

    def factor(self):
        return min(self.width() / 960, self.height() / 320)

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), Qt.white)
            painter.translate(self.width() / 2, self.height() / 2)
            painter.scale(self.factor(), self.factor())
            painter.translate(-480, -160)
            self.draw(painter)

    def pointer(self, e):
        e.accept()
        if e.type() in (QEvent.MouseButtonPress, QEvent.TabletPress):
            if e.button() == Qt.RightButton or (
                e.type() == QEvent.TabletPress
                and e.pointerType() == QPointingDevice.PointerType.Eraser
            ):
                self.undo()
                return
            self.active = True
            self.strokes.append([])
        if self.active:
            point = (
                e.position() - QPointF(self.width() / 2, self.height() / 2)
            ) / self.factor() + QPointF(480, 160)
            if self.rect().contains(e.position().toPoint()):
                line = self.strokes[-1]
                if not line or line[-1] != point:
                    line.append(point)
                    self.update()
                    self.changed.emit()
        if e.type() in (QEvent.MouseButtonRelease, QEvent.TabletRelease):
            self.active = False

    mousePressEvent = mouseMoveEvent = mouseReleaseEvent = tabletEvent = pointer


class InkMath(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.setWindowTitle("Ink to LaTeX")
        self.resize(910, 590)
        self.setSizeGripEnabled(True)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Write one equation with your pen or mouse. Right-click to undo the last stroke."
            )
        )
        self.pad = Pad()
        layout.addWidget(self.pad, 3)

        def row():
            box = QHBoxLayout()
            layout.addLayout(box)
            return box

        def button(box, name, fn):
            b = QPushButton(name)
            b.setAutoDefault(False)
            b.clicked.connect(lambda: fn())
            box.addWidget(b)
            return b

        top = row()
        load = button(top, "Use slide ink", lambda: self.pad.load(visible_ink(w)))
        load.setEnabled(bool(visible_ink(w)))
        load.setToolTip(
            "Replace the pad with visible pen strokes from this slide. The slide stays unchanged."
        )
        button(top, "Undo stroke", self.pad.undo)
        button(top, "Clear pad", lambda: self.pad.load([]))
        top.addStretch()
        self.read = button(top, "Recognize", self.recognize)
        self.read.setEnabled(False)
        self.status = QLabel(
            "Recognition runs locally with Qwen3 VL. Review symbols before inserting."
        )
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.code = QPlainTextEdit()
        self.code.setAccessibleName("LaTeX source")
        self.code.setPlaceholderText(
            "Recognized LaTeX appears here. You can also type or paste an equation."
        )
        self.code.setStyleSheet("font: 18px 'DejaVu Sans Mono'; padding: 8px")
        layout.addWidget(self.code, 1)
        bottom = row()
        self.engine = QComboBox()
        self.engine.addItems(["LaTeX", "MathText"])
        self.engine.setCurrentIndex(0 if which("pdflatex") else 1)
        from .equation_preview import Preview

        preview = Preview(self, self.code, lambda: self.engine.currentIndex() == 0)
        self.engine.currentIndexChanged.connect(preview.schedule)
        layout.insertWidget(layout.count() - 1, preview)
        bottom.addWidget(self.engine)
        self.copy = button(
            bottom,
            "Copy LaTeX",
            lambda: QApplication.clipboard().setText(self.code.toPlainText()),
        )
        bottom.addStretch()
        button(bottom, "Cancel", self.reject)
        self.insert = button(bottom, "Insert equation", self.apply)
        self.insert.setObjectName("primary")
        self.code.textChanged.connect(self.enable)
        self.pad.changed.connect(self.changed)
        self.enable()

    def changed(self):
        self.read.setEnabled(bool(self.pad.strokes))
        if self.code.toPlainText():
            self.status.setText(
                "The handwriting changed. Recognize again to replace the text below."
            )

    def enable(self):
        for button in (self.copy, self.insert):
            button.setEnabled(bool(self.code.toPlainText().strip()))

    def recognize(self):
        def done(text, folder):
            self.code.setPlainText(text)
            self.status.setText(
                "Check the transcription, especially signs, fractions and exponents."
            )
            self.code.setFocus()

        with TemporaryDirectory() as folder:
            path = Path(folder) / "ink.png"
            if not self.pad.snapshot().save(str(path)):
                self.status.setText("Could not save temporary handwriting.")
                return
            run(self.w, {"mode": "ink_math", "image": str(path)}, done)

    def apply(self):
        try:
            expr = clean(self.code.toPlainText())
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        latex = self.engine.currentIndex() == 0

        def done(_, folder):
            path = folder / "formula.png"
            im = QImage(str(path))
            if im.isNull():
                raise ValueError("The equation could not be rendered.")
            size = im.size().scaled(1300, 260, Qt.KeepAspectRatio)
            w = self.w
            key = persistence.ingest(w.root, path, w.data, {})
            o = layer("Image", "Equation")
            o.update(
                formula=expr,
                latex=latex,
                asset=key,
                w=size.width(),
                h=size.height(),
                x=(1920 - size.width()) // 2,
                y=(1080 - size.height()) // 2,
                length=w.s["frames"],
            )
            w.before()
            w.layers.append(o)
            w.index = len(w.layers) - 1
            w.redraw()
            w.backup()
            self.accept()

        run(self.w, {"mode": "latex" if latex else "math", "formula": expr}, done)
