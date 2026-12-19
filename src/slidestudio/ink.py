"""Local, time-stamped annotations in 1920-by-1080 slide coordinates."""

from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import (
    QActionGroup,
    QColor,
    QKeySequence,
    QPainter,
    QPointingDevice,
    QShortcut,
)
from PySide6.QtWidgets import QColorDialog, QInputDialog, QMenu, QWidget

from .domain import layer
from .render import paint


def annotation(tool, frame, x, y):
    o = layer("Ink", tool)
    o.update(
        start=frame,
        x=0,
        y=0,
        w=1920,
        h=1080,
        points=[[0, x, y]],
        color={
            "Pen": "#e63b52",
            "Highlighter": "#ffe65c",
            "Laser": "#ef2447",
            "Spotlight": "#000000",
            "Magnifier": "#000000",
        }[tool],
        tool=tool,
    )
    return o


def hit(o, x, y, elapsed):
    radius = 14 + o.get("stroke", 46 if o["tool"] == "Highlighter" else 9) / 2
    _, a, b = o["points"][0]
    for stamp, c, d in o["points"]:
        if stamp > elapsed:
            break
        dx, dy = c - a, d - b
        u = max(0, min(1, ((x - a) * dx + (y - b) * dy) / (dx * dx + dy * dy or 1)))
        if (x - a - u * dx) ** 2 + (y - b - u * dy) ** 2 <= radius**2:
            return True
        a, b = c, d
    return False


class Drawing(QObject):
    def __init__(self, w, pad=None):
        self.view = pad if pad is not None else w.canvas
        super().__init__(self.view)
        self.w = w
        self.pad = pad
        self.active = None
        self.erasing = self.changed = False
        self.colors = {}
        self.widths = {"Pen": 9, "Highlighter": 46}
        self.tool = "Pen" if pad else "Select"
        self.menu = QMenu("Draw", w if not pad else pad)
        self.menu.setToolTipsVisible(True)
        group = QActionGroup(self.menu)
        self.actions = {}
        for name, tip in [
            ("Select", "Return to normal slide editing (Esc)."),
            ("Magnifier", "Hold and drag for a 2× lens. Record to replay its path."),
            ("Spotlight", "Drag to focus attention. Release to clear the spotlight."),
            ("Pen", "Write on the slide. Press harder for a thicker line."),
            ("Highlighter", "Highlight with translucent ink."),
            (
                "Eraser",
                "Remove a whole stroke. You can also use the pen eraser or right button.",
            ),
        ]:
            if pad and name == "Select":
                continue
            action = self.menu.addAction(name)
            action.setToolTip(tip)
            action.setCheckable(True)
            action.setChecked(name == self.tool)
            group.addAction(action)
            action.triggered.connect(lambda _, n=name: self.choose(n))
            self.actions[name] = action
        self.menu.addSeparator()
        self.menu.addAction("Ink color…", self.color)
        self.menu.addAction("Stroke width…", self.width)
        self.smart = self.menu.addAction("Smart Pen")
        self.smart.setCheckable(True)
        self.smart.setToolTip(
            "Straighten lines, arrows, circles, ellipses and rectangles on pen release."
        )
        self.spot = None
        self.pressure = self.menu.addAction("Pen pressure")
        self.pressure.setCheckable(True)
        self.pressure.setChecked(True)
        self.pressure.setToolTip(
            "Vary pen thickness with stylus pressure. Mouse strokes stay uniform."
        )
        if not pad:
            w.menuBar().addMenu(self.menu)
            self.menu.addAction(w.commands["Ink to LaTeX"])
            self.menu.addAction(w.commands["Ink Replay"])
            self.menu.addAction(w.commands["Teaching Mode"])
            self.menu.addAction("Clear unlocked ink on slide", self.clear)
            self.escape = QShortcut(
                QKeySequence("Esc"), self.view, activated=lambda: self.choose("Select")
            )
            self.escape.setEnabled(False)
        self.view.setAttribute(Qt.WA_AcceptTouchEvents, bool(pad))
        self.view.installEventFilter(self)

    def convert(self):
        from .ink_math import InkMath

        self.w.stop()
        self.choose("Select")
        dialog = InkMath(self.w)
        dialog.exec()
        dialog.deleteLater()

    def choose(self, name):
        self.finish()
        self.tool = name
        if name in self.actions:
            self.actions[name].setChecked(True)
        if not self.pad:
            self.escape.setEnabled(name != "Select")
            self.view.setAttribute(Qt.WA_AcceptTouchEvents, name != "Select")
            self.w.statusBar().showMessage(
                name + " • Esc to select" if name != "Select" else "Select"
            )
        self.view.setCursor(Qt.ArrowCursor if name == "Select" else Qt.CrossCursor)

    def color(self):
        name = "Highlighter" if self.tool == "Highlighter" else "Pen"
        color = QColorDialog.getColor(
            QColor(self.colors.get(name, annotation(name, 0, 0, 0)["color"])),
            self.view,
            name + " color",
        )
        if color.isValid():
            self.colors[name] = color.name()
            self.choose(name)

    def width(self):
        name = "Highlighter" if self.tool == "Highlighter" else "Pen"
        width, ok = QInputDialog.getInt(
            self.view, name, "Width in slide pixels", self.widths[name], 1, 120
        )
        if ok:
            self.widths[name] = width
            self.choose(name)

    def clear(self):
        layers = self.w.layers
        keep = [o for o in layers if o["kind"] != "Ink" or o["locked"]]
        if len(keep) != len(layers):
            self.w.before()
            layers[:] = keep
            self.changed = True
            self.finish()

    def finish(self):
        if self.active and self.active["tool"] == "Pen" and self.smart.isChecked():
            from .smart_ink import straighten

            straighten(self.active)
        if self.spot is not None:
            self.spot = None
            self.view.update()
        self.active = None
        self.erasing = False
        if self.changed:
            self.changed = False
            self.w.index = -1
            self.w.redraw()
            self.w.backup()

    def erase(self, layers, x, y, t):
        for o in reversed(layers):
            if o["kind"] != "Ink" or o["locked"] or o["hidden"]:
                continue
            live = self.pad and self.pad.panel.state == "recording"
            end = o.get("until", 10**10) if live else o["start"] + o["length"]
            if o["start"] <= t < end and hit(o, x, y, t - o["start"] + o["offset"]):
                if live:
                    o["until"] = t
                else:
                    if not self.changed:
                        self.w.before()
                    self.changed = True
                    layers.remove(o)
                break

    def eventFilter(self, view, e):
        kind = e.type()
        if self.tool == "Select" or (
            self.pad and getattr(self.pad, "for_audience", False)
        ):
            return False
        if kind in (
            QEvent.TouchBegin,
            QEvent.TouchUpdate,
            QEvent.TouchEnd,
            QEvent.TouchCancel,
            QEvent.ContextMenu,
        ):
            e.accept()
            return True
        press = kind in (
            QEvent.TabletPress,
            QEvent.MouseButtonPress,
            QEvent.MouseButtonDblClick,
        )
        release = kind in (QEvent.TabletRelease, QEvent.MouseButtonRelease)
        if (
            not press
            and not release
            and kind not in (QEvent.TabletMove, QEvent.MouseMove)
        ):
            return False
        e.accept()
        if self.pad:
            self.pad.sync_view()
        live = self.pad and self.pad.panel.state == "recording"
        if not live and self.tool in ("Spotlight", "Magnifier"):
            if release:
                self.finish()
            elif press or self.spot is not None:
                self.spot = (e.position() - view.origin) / view.scale
                view.update()
            return True
        if (
            self.pad
            and not live
            and not (
                getattr(self.pad.panel, "teaching", False)
                and self.pad.panel.state == "idle"
            )
        ):
            self.finish()
            return True
        if release:
            if live and self.active and self.active["tool"] in ("Laser", "Spotlight", "Magnifier"):
                self.active["until"] = self.pad.frame() + 4
            self.finish()
            return True
        if not press and not (self.active or self.erasing):
            return True
        from .director import camera

        w = self.w
        if press:
            self.finish()
            if not self.pad:
                w.stop()
        if live:
            panel = self.pad.panel
            t = self.pad.frame()
            now = min(w.s["frames"] - 1, panel.base + round(panel.elapsed * 30) + t)
            layers = panel.ink
        else:
            t = now = w.t
            layers = w.layers
        zoom, dx, dy = camera(w.s, now)
        pos = ((e.position() - view.origin) / view.scale - QPointF(dx, dy)) / zoom
        if press and not (0 <= pos.x() <= 1920 and 0 <= pos.y() <= 1080):
            return True
        x, y = round(max(0, min(1920, pos.x()))), round(max(0, min(1080, pos.y())))
        tablet = kind in (QEvent.TabletPress, QEvent.TabletMove)
        if press:
            self.erasing = (
                self.tool == "Eraser"
                or bool(e.buttons() & Qt.RightButton)
                or (tablet and e.pointerType() == QPointingDevice.PointerType.Eraser)
            )
        if self.erasing:
            self.erase(layers, x, y, t)
        elif press:
            if not live:
                w.before()
                self.changed = True
            o = self.active = annotation(self.tool, t if live else 0, x, y)
            o["length"] = w.s["frames"]
            if self.tool in self.colors:
                o["color"] = self.colors[self.tool]
            if self.tool in self.widths:
                o["stroke"] = self.widths[self.tool]
            if tablet and self.tool == "Pen" and self.pressure.isChecked():
                o["pressure"] = [round(e.pressure(), 3)]
            layers.append(o)
        else:
            o = self.active
            point = [t - o["start"] if live else 0, x, y]
            if point != o["points"][-1]:
                o["points"].append(point)
                if "pressure" in o:
                    o["pressure"].append(round(e.pressure(), 3) if tablet else 1)
        view.update()
        return True


class Pad(QWidget):
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.drawing = Drawing(panel.w, self)
        self.setMinimumSize(280, 160)
        self.setToolTip(
            "Drag to draw while recording. Laser follows the pointer while pressed."
        )

    @property
    def tool(self):
        return self.drawing.tool

    @tool.setter
    def tool(self, name):
        self.drawing.choose(name)

    def frame(self):
        import time

        return (
            max(0, round((time.monotonic() - self.panel.session.epoch) * 30))
            if self.panel.state == "recording"
            else 0
        )

    def clear(self):
        if self.panel.state == "recording":
            for o in self.panel.ink:
                o.setdefault("until", self.frame())
            self.drawing.finish()
            self.update()

    def sync_view(self):
        self.scale = min(self.width() / 1920, self.height() / 1080)
        self.origin = QPointF(
            self.width() / 2 - 960 * self.scale, self.height() / 2 - 540 * self.scale
        )

    def paintEvent(self, e):
        w = self.panel.w
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#192938"))
        self.sync_view()
        p.translate(self.origin)
        p.scale(self.scale, self.scale)
        t = self.frame()
        teaching = getattr(self.panel, "teaching", False)
        scene = dict(
            w.s, layers=[o for o in w.layers if teaching or o["kind"] != "Video"]
        )
        if teaching:
            # A manually selected slide is immediately readable at any frame.
            scene["dip"] = 0
        now = min(
            w.s["frames"] - 1, self.panel.base + round(self.panel.elapsed * 30) + t
        )
        for o in self.panel.ink:
            if o["start"] <= t < o.get("until", 10**9):
                scene["layers"].append(
                    dict(o, start=now - (t - o["start"]), length=10**9)
                )
        paint(p, scene, w.data, w.root, now, decoder=w.decoder if teaching else None)
        if self.drawing.spot is not None:
            from .render import lens_effect

            lens_effect(p, self.drawing.tool, self.drawing.spot, scene, w.data, w.root, now, w.decoder if teaching else None)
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
