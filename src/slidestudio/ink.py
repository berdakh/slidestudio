"""Local, time-stamped annotations in 1920-by-1080 slide coordinates."""

from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QPainter, QColor, QPen
from .render import paint
from .domain import layer


def annotation(tool, frame, x, y):
    o = layer("Ink", tool)
    o.update(
        start=frame,
        x=0,
        y=0,
        w=1920,
        h=1080,
        points=[[0, x, y]],
        color={"Pen": "#e63b52", "Highlighter": "#ffe65c", "Laser": "#ef2447"}[tool],
        tool=tool,
    )
    return o


class Pad(QWidget):
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.tool = "Pen"
        self.active = None
        self.setMinimumSize(280, 160)
        self.setToolTip(
            "Drag to draw while recording. Laser follows the pointer while pressed."
        )

    def position(self, e):
        p = (e.position() - self.origin) / self.scale
        return round(max(0, min(1920, p.x()))), round(max(0, min(1080, p.y())))

    def frame(self):
        import time

        return (
            max(0, round((time.monotonic() - self.panel.session.epoch) * 30))
            if self.panel.state == "recording"
            else 0
        )

    def mousePressEvent(self, e):
        if self.panel.state != "recording" or e.button() != Qt.LeftButton:
            return
        self.active = annotation(self.tool, self.frame(), *self.position(e))
        self.panel.ink.append(self.active)
        self.update()

    def mouseMoveEvent(self, e):
        if self.active and self.panel.state == "recording":
            point = [self.frame() - self.active["start"], *self.position(e)]
            if point != self.active["points"][-1]:
                self.active["points"].append(point)
            self.update()

    def mouseReleaseEvent(self, e):
        if (
            self.active
            and self.panel.state == "recording"
            and self.active["tool"] == "Laser"
        ):
            self.active["until"] = self.frame() + 4
        self.active = None

    def clear(self):
        if self.panel.state == "recording":
            for o in self.panel.ink:
                o.setdefault("until", self.frame())
            self.active = None
            self.update()

    def paintEvent(self, e):
        w = self.panel.w
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#192938"))
        self.scale = min(self.width() / 1920, self.height() / 1080)
        self.origin = QPointF(
            self.width() / 2 - 960 * self.scale, self.height() / 2 - 540 * self.scale
        )
        p.translate(self.origin)
        p.scale(self.scale, self.scale)
        t = self.frame()
        scene = dict(w.s, layers=[o for o in w.layers if o["kind"] != "Video"])
        now = min(
            w.s["frames"] - 1, self.panel.base + round(self.panel.elapsed * 30) + t
        )
        for o in self.panel.ink:
            if o["start"] <= t < o.get("until", 10**9):
                scene["layers"].append(
                    dict(o, start=now - (t - o["start"]), length=10**9)
                )
        paint(p, scene, w.data, w.root, now)
        if (
            getattr(self, "for_audience", False)
            and self.panel.mirror_camera.isChecked()
        ):
            pic = self.panel.camera.pixmap()
            if pic and not pic.isNull():
                corner = self.panel.corner.currentText()
                pic = pic.scaledToWidth(420)
                p.drawPixmap(
                    1450 if "right" in corner else 50,
                    1030 - pic.height() if "Bottom" in corner else 50,
                    pic,
                )
        p.end()
