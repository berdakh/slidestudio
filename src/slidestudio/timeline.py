from PySide6.QtCore import Qt, QEvent, QKeyCombination, QSize, QRectF, QPointF
from PySide6.QtGui import QColor, QCursor, QKeySequence, QPainter, QPolygonF, QPen, QShortcut
from PySide6.QtWidgets import (
    QWidget,
    QStyledItemDelegate,
    QScrollBar,
    QPushButton,
    QCheckBox,
    QHBoxLayout,
    QLabel,
)


def trim(clip, mode, delta, duration, source=None):
    start, n, off = clip["start"], clip["length"], clip["offset"]
    if clip["locked"]:
        return start, n, off
    if mode == "left":
        step = max(-start, -off if source else -start, min(delta, n - 1))
        return start + step, n - step, off + step if source else off
    if mode == "right":
        return (
            start,
            max(
                1,
                min(n + delta, duration - start, source - off if source else duration),
            ),
            off,
        )
    return max(0, min(start + delta, duration - n)), n, off


class Ruler(QWidget):
    def __init__(self, w):
        super().__init__()
        self.w = w
        self.setFixedHeight(38)

    def paintEvent(self, e):
        w = self.w
        p = QPainter(self)
        x, k, first = w.lanes.mapping()
        p.setPen(QColor("#bbbbbb" if getattr(w, "dark", False) else "#526684"))
        ranges = getattr(w, "voice_ranges", None)
        if ranges and not ranges.show_all.isChecked():
            count = sum(o["kind"] == "Audio" for o in w.layers)
            p.drawText(10, 18, f"AUDIO   /   {count}")
        else:
            p.drawText(10, 18, "LAYER   /   " + str(len(w.layers)))
        step = next(
            (
                s
                for s in (
                    1,
                    3,
                    6,
                    15,
                    30,
                    60,
                    150,
                    300,
                    600,
                    900,
                    1800,
                    3600,
                    9000,
                    18000,
                    36000,
                    90000,
                    180000,
                    360000,
                    900000,
                    1800000,
                )
                if k * s >= 70
            ),
            1800000,
        )
        for t in range(
            (first + step - 1) // step * step,
            min(w.s["frames"], first + w.lanes.span()) + 1,
            step,
        ):
            px = round(x + (t - first) * k)
            p.drawLine(px, 24, px, 37)
            if px + 68 < self.width():
                p.drawText(px + 4, 32, f"{t // 1800}:{t // 30 % 60:02}.{t % 30:02}")
        for m in w.s.get("markers", []):
            pos = round(x + (m["time"] - first) * k)
            if pos >= x:
                p.fillRect(pos, 0, 3, 16, QColor("#b96317"))
                p.drawText(pos + 4, 12, m["label"][:14])
        head = round(x + (w.t - first) * k)
        if x <= head <= self.width():
            p.setBrush(QColor("#ee5476"))
            p.setPen(Qt.NoPen)
            p.drawPolygon(
                QPolygonF(
                    [
                        QPointF(head + dx, dy)
                        for dx, dy in [(-6, 15), (6, 15), (6, 27), (0, 37), (-6, 27)]
                    ]
                )
            )
        p.end()

    def mousePressEvent(self, e):
        self.w.tracks.setFocus(Qt.MouseFocusReason)
        self.w.seek(self.w.lanes.frame(e.position().x()))

    def wheelEvent(self, event):
        if self.w.lanes.wheel(event, ruler=True):
            event.accept()
        else:
            super().wheelEvent(event)

    def event(self, event):
        if event.type() == QEvent.NativeGesture and self.w.lanes.gesture(event, self):
            return True
        return super().event(event)


class Lanes(QStyledItemDelegate):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.drag = None
        from .strips import Tiles

        self.tiles = Tiles(w)
        self.zoom = 1
        self.wheel_delta = 0
        self.scroll = QScrollBar(Qt.Horizontal)
        self.ruler = Ruler(w)
        self.snap = QCheckBox("Snap")
        self.snap.setChecked(True)
        row = w.timeline.itemAt(0).layout()
        row.addWidget(self.snap)
        tools = QHBoxLayout()
        tools.setSpacing(4)
        self.label = QPushButton("1×")
        self.label.setMinimumWidth(42)
        self.label.setAccessibleName("Fit timeline")
        self.label.setToolTip("Show the entire timeline")
        self.label.clicked.connect(lambda: self.set_zoom(1))
        for label, name, factor in [("−", "Zoom out", 0.5), ("+", "Zoom in", 2)]:
            button = QPushButton(label)
            button.setFixedWidth(34)
            font = button.font()
            font.setBold(True)
            button.setFont(font)
            button.setAccessibleName(name)
            button.setToolTip(f"{name} at the playhead")
            button.clicked.connect(lambda _, value=factor: self.magnify(value))
            tools.addWidget(button)
            if factor == 0.5:
                tools.addWidget(self.label)
        row.insertLayout(4, tools)
        margins = w.timeline.contentsMargins()
        w.timeline.setContentsMargins(margins.left(), 5, margins.right(), 5)
        w.timeline.insertWidget(1, self.ruler)
        w.timeline.addWidget(self.scroll)
        self.scroll.valueChanged.connect(self.repaint)
        w.tracks.setMaximumHeight(4000)
        from PySide6.QtWidgets import QAbstractItemView

        w.tracks.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        w.tracks.setMouseTracking(True)
        w.tracks.setItemDelegate(self)
        w.tracks.setToolTip(
            "Spread two fingers or pinch them together over the timeline to zoom. You can also zoom with Ctrl+scroll or scroll over audio. Scroll over track names to move vertically. L locks editing. M mutes audio. S solos audio. Drag a diamond to retime it. Double-click a visual clip to insert a key. Right-click a diamond to remove it."
        )
        # Touchégg on Pop!_OS sends Ctrl plus keypad Add/Subtract for pinch.
        for key, factor in ((Qt.Key_Plus, 1.2), (Qt.Key_Minus, 1 / 1.2)):
            keys = QKeyCombination(Qt.ControlModifier | Qt.KeypadModifier, key)
            shortcut = QShortcut(QKeySequence(keys), w)
            shortcut.activated.connect(
                lambda scale=factor: self.zoom_at_cursor(scale)
            )
        self.magnify(1)

    def repaint(self):
        self.ruler.update()
        self.w.tracks.viewport().update()

    def span(self):
        return max(1, int(self.w.s["frames"] / self.zoom))

    def zoom_blocked(self):
        ranges = getattr(self.w, "voice_ranges", None)
        return self.drag or (ranges and ranges.anchor is not None)

    def wheel(self, event, *, ruler=False):
        pos = event.position()
        x, _, _ = self.mapping()
        controlled = bool(event.modifiers() & Qt.ControlModifier)
        if ruler:
            ordinary_audio_scroll = False
        else:
            row = self.w.tracks.indexAt(pos.toPoint()).row()
            ordinary_audio_scroll = (
                0 <= row < len(self.w.layers) and self.w.layers[row]["kind"] == "Audio"
                and not event.modifiers() & Qt.ShiftModifier
            )
        if pos.x() < x or not (controlled or ordinary_audio_scroll):
            self.wheel_delta = 0
            return False
        if self.zoom_blocked():
            return True
        delta = event.angleDelta().y() or 2 * event.pixelDelta().y()
        if not delta:
            return False
        if self.wheel_delta * delta < 0 or event.phase() == Qt.ScrollBegin:
            self.wheel_delta = 0
        self.wheel_delta += delta
        steps = int(self.wheel_delta / 120)
        self.wheel_delta -= steps * 120
        if steps:
            self.magnify(2 ** max(-24, min(24, steps)), pos.x())
        return True

    def gesture(self, event, widget):
        if event.gestureType() != Qt.ZoomNativeGesture:
            return False
        # Qt can forward a native window event with its original local position.
        position = widget.mapFromGlobal(event.globalPosition()).x()
        left, _, _ = self.mapping()
        if not left <= position < self.w.tracks.viewport().width():
            return False
        if not self.zoom_blocked():
            self.magnify(max(0.25, min(4, 1 + event.value())), position)
        event.accept()
        return True

    def zoom_at_cursor(self, scale):
        if self.zoom_blocked():
            return
        left, _, _ = self.mapping()
        global_position = QCursor.pos()
        for widget in (self.w.tracks.viewport(), self.ruler):
            position = widget.mapFromGlobal(global_position)
            if widget.isVisible() and widget.rect().contains(position) and position.x() >= left:
                self.magnify(scale, position.x())
                break

    def fit_range(self, start, end):
        padding = max(2, (end - start) // 8)
        self.set_zoom(self.w.s["frames"] / (end - start + padding * 2))
        self.scroll.setValue((start + end - self.span()) // 2)

    def magnify(self, factor, pointer=None):
        self.set_zoom(self.zoom * factor, pointer)

    def set_zoom(self, zoom, pointer=None):
        if pointer is not None:
            x, k, _ = self.mapping()
            anchor = self.frame(pointer)
            fraction = (pointer - x) / (k * self.span())
        # Scale the limit with duration so an hour-long clip can be edited closely.
        limit = 1 << max(0, self.w.s["frames"].bit_length() - 3)
        self.zoom = max(1, min(limit, zoom))
        label = f"{self.zoom:.2f}".rstrip("0").rstrip(".")
        self.label.setText(f"{label}×")
        self.scroll.setRange(0, self.w.s["frames"] - self.span())
        self.scroll.setPageStep(self.span())
        self.scroll.setVisible(self.zoom > 1)
        if pointer is None:
            self.wheel_delta = 0
            self.scroll.setValue(self.w.t - self.span() // 2)
        else:
            self.scroll.setValue(anchor - round(fraction * self.span()))
        self.repaint()

    def mapping(self):
        width = self.w.tracks.viewport().width()
        x = min(248, width // 3)
        return x, max(1, width - x - 4) / self.span(), self.scroll.value()

    def frame(self, px):
        x, k, first = self.mapping()
        return round((px - x) / k + first)

    def sizeHint(self, option, index):
        return QSize(100, 50)

    def paint(self, p, opt, idx):
        w = self.w
        if idx.row() >= len(w.layers):
            return
        o = w.layers[idx.row()]
        r = opt.rect
        ranges = getattr(w, "voice_ranges", None)
        if ranges and idx.row() in ranges.rows:
            ranges.paint(p, r, idx.row())
            return
        x, k, first = self.mapping()
        p.save()
        dark = getattr(w, "dark", False)
        p.fillRect(
            r,
            QColor(
                ("#414141" if idx.row() == w.index else "#242424")
                if dark
                else "#eaf0ff"
                if idx.row() == w.index
                else "#ffffff"
            ),
        )
        p.setPen(QColor("#eeeeee" if dark else "#2e4361"))
        title = (
            ("Linked · " if o.get("group") else "")
            + ("Solo · " if o.get("solo") else "")
            + ("Locked · " if o["locked"] else "")
            + ("Muted · " if o["mute"] and not o.get("detached") else "")
            + o["kind"]
            + "   "
            + o["text"]
        )
        p.drawText(
            9,
            r.y() + 30,
            p.fontMetrics().elidedText(title, Qt.ElideRight, max(1, x - 98)),
        )
        enabled = self.sound(o)
        for i, (label, field) in enumerate(zip("LMS", ("locked", "mute", "solo"))):
            if i and not enabled:
                continue
            box = QRectF(x - 84 + i * 26, r.y() + 13, 22, 23)
            on = o.get(field)
            p.setPen(Qt.NoPen)
            p.setBrush(
                QColor(
                    ("#455ed1", "#b93856", "#087767")[i]
                    if on
                    else "#383838"
                    if dark
                    else "#e4ecf7"
                )
            )
            p.drawRoundedRect(box, 5, 5)
            p.setPen(QColor("#ffffff" if on or dark else "#415474"))
            p.drawText(box, Qt.AlignCenter, label)
        p.setClipRect(x, r.y(), r.width() - x, r.height())
        p.fillRect(
            x, r.y(), r.width() - x, 49, QColor("#161616" if dark else "#eef2fa")
        )
        a = x + (o["start"] - first) * k
        b = a + k * o["length"]
        audio = o["kind"] == "Audio"
        category = (
            "Caption"
            if o.get("caption")
            else "Equation"
            if o.get("formula")
            else o["kind"]
        )
        shades = {
            "Audio": ("#a1e3ce", "#82d8bb"),
            "Video": ("#bee3ff", "#255175"),
            "Image": ("#ffdfb4", "#70462d"),
            "Text": ("#dce2ff", "#364880"),
            "Caption": ("#ffeead", "#805121"),
            "Equation": ("#f2d6ff", "#6b3d7e"),
            "Ink": ("#ffcad9", "#793656"),
        }
        tint = shades.get(category, ("#dcd5fe", "#53417d"))[int(dark)]
        p.setBrush(
            QColor(tint if not o["hidden"] else ("#484848" if dark else "#d6dbe4"))
        )
        selected = idx.row() == w.index
        p.setPen(
            QPen(
                QColor(("#66e5bd" if dark else "#2954cb") if selected else tint),
                2 if selected else 1,
            )
        )
        p.drawRoundedRect(QRectF(a, r.y() + 3, max(2, b - a), 44), 5, 5)
        if o.get("times"):
            p.setPen(QColor("#197261"))
            for start, _ in o["times"][1:]:
                px = round(a + (start / 800 - o["offset"]) * k)
                if a < px < b:
                    p.drawLine(px, r.y() + 4, px, r.y() + 45)
        meta = w.data["assets"].get(o["asset"], {})
        if (
            meta.get("path")
            and o["kind"] in ("Video", "Audio")
            and b > x
            and a < r.right()
        ):
            path = w.root / meta["path"]
            p.save()
            p.setClipRect(
                QRectF(a + 1, r.y() + 4, max(0, b - a - 2), 42), Qt.IntersectClip
            )
            if audio:
                self.tiles.peaks(p, o, path, a, b, k, x, r.right(), r.y())
            else:
                self.tiles.strip(p, o, path, a, b, k, x, r.right(), r.y())
                if self.sound(o):
                    p.fillRect(QRectF(a, r.y() + 31, b - a, 15), QColor("#163936"))
                    self.tiles.peaks(
                        p, o, path, a, b, k, x, r.right(), r.y(), compact=True
                    )
            p.restore()
        elif b - max(a, x) > 75:
            p.setPen(QColor("#f6f6fc" if dark else "#203965"))
            label = o["text"].replace("\n", " ")[:65]
            name = f"{o['length'] / 30:g} s     {label}"
            p.drawText(
                round(max(x, a)) + 12,
                r.y() + 30,
                p.fontMetrics().elidedText(
                    name, Qt.ElideRight, max(1, round(b - max(x, a)) - 24)
                ),
            )
        for point in (a + 4, b - 4):
            p.fillRect(round(point), r.y() + 14, 2, 22, QColor("#506887"))
        for key in o.get("keys", []):
            px = round(a + (key["time"] - o["offset"]) * k)
            if a <= px < b:
                cy = r.y() + 11
                p.setPen(QColor("#50249b"))
                p.setBrush(QColor("#f7be3c"))
                p.drawPolygon(
                    QPolygonF(
                        [
                            QPointF(px + dx, cy + dy)
                            for dx, dy in [(0, -7), (7, 0), (0, 7), (-7, 0)]
                        ]
                    )
                )
        p.fillRect(round(x + (w.t - first) * k), r.y(), 2, 50, QColor("#e74364"))
        p.restore()
        if ranges and ranges.selected:
            ranges.paint(p, r, idx.row())

    def sound(self, o):
        return (
            o["kind"] in ("Audio", "Video")
            and not o.get("detached")
            and self.w.data["assets"].get(o["asset"], {}).get("audio")
        )

    def key_at(self, o, px, py):
        if abs(py - 11) > 9:
            return None
        x, k, first = self.mapping()
        keys = [
            q
            for q in o.get("keys", [])
            if o["offset"] <= q["time"] < o["offset"] + o["length"]
        ]
        candidates = [
            (abs(x + (o["start"] + q["time"] - o["offset"] - first) * k - px), i, q)
            for i, q in enumerate(keys)
        ]
        if candidates and min(candidates)[0] <= 8:
            return min(candidates)[2]

    def handle(self, e):
        w = self.w
        if hasattr(w, "voice_ranges") and w.voice_ranges.handle(e):
            return True
        if e.type() == QEvent.MouseButtonRelease and self.drag:
            changed = self.drag[-1]
            self.drag = None
            if changed:
                w.redraw()
            return True
        if e.type() not in (
            QEvent.MouseButtonPress,
            QEvent.MouseMove,
            QEvent.MouseButtonDblClick,
        ):
            return False
        x, k, first = self.mapping()
        px = e.position().x()
        t = self.frame(px)
        if self.drag and e.type() == QEvent.MouseMove:
            original, origin, mode, changed = self.drag
            if abs(px - origin) < 3 and not changed:
                return True
            delta = round((px - origin) / k)
            if w.obj is None or w.obj["id"] != original["id"]:
                self.drag = None
                return True
            if not changed:
                w.before()
                self.drag[-1] = True
            if isinstance(mode, dict):
                keys = w.obj["keys"]
                index = keys.index(mode)
                lo = max(
                    original["offset"], keys[index - 1]["time"] + 1 if index else 0
                )
                hi = min(
                    original["offset"] + original["length"] - 1,
                    keys[index + 1]["time"] - 1 if index + 1 < len(keys) else 10**10,
                )
                mode["time"] = max(lo, min(hi, original["keytime"] + delta))
                w.seek(mode["time"] - original["offset"] + original["start"])
                return True
            if self.snap.isChecked():
                marks = [0, w.s["frames"], w.t] + [
                    v
                    for item in w.layers
                    if item != w.obj
                    for v in (item["start"], item["start"] + item["length"])
                ]
                edges = [
                    original["start"] + v
                    for v in (
                        [0, original["length"]]
                        if mode == "move"
                        else [0 if mode == "left" else original["length"]]
                    )
                ]
                adjust = min(
                    (m - edge - delta for m in marks for edge in edges), key=abs
                )
                if abs(adjust * k) < 7:
                    delta += adjust
            start, n, off = trim(
                original,
                mode,
                delta,
                w.s["frames"],
                w.data["assets"].get(original["asset"], {}).get("frames"),
            )
            if mode == "move" and w.obj.get("group"):
                from .editing import move_group

                move_group(w.layers, w.obj, start - w.obj["start"], w.s["frames"])
            else:
                w.obj.update(start=start, length=n, offset=off)
            w.canvas.update()
            self.repaint()
            return True
        idx = w.tracks.indexAt(e.position().toPoint()).row()
        if idx < 0 or idx >= len(w.layers):
            return False
        o = w.layers[idx]
        if e.type() == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
            w.tracks.setFocus(Qt.MouseFocusReason)
            from .workspace import inspect_selection

            inspect_selection(w)
        py = e.position().y() - w.tracks.visualItemRect(w.tracks.item(idx)).y()
        if px < x:
            n = int((px - x + 84) // 26)
            if 0 <= n < 3 and 12 <= py <= 37 and (not n or self.sound(o)):
                if e.type() == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
                    w.stop()
                    w.tracks.setCurrentRow(idx)
                    if n and o["locked"]:
                        return True
                    field = ("locked", "mute", "solo")[n]
                    w.before()
                    o[field] = not o.get(field)
                    if field == "solo" and o[field]:
                        o["mute"] = False
                    if field == "mute" and o[field]:
                        o["solo"] = False
                    w.redraw()
                return True
            return False
        key = self.key_at(o, px, py)
        if key and not o["locked"] and e.type() == QEvent.MouseButtonPress:
            w.tracks.setCurrentRow(idx)
            w.seek(o["start"] + key["time"] - o["offset"])
            if e.button() == Qt.LeftButton:
                self.drag = [dict(o, keytime=key["time"]), px, key, False]
            return True
        if e.type() == QEvent.MouseButtonDblClick and e.button() == Qt.LeftButton:
            self.drag = None
            if (
                not o["locked"]
                and o["kind"] not in ("Audio", "Ink")
                and o["start"] <= t < min(w.s["frames"], o["start"] + o["length"])
            ):
                from .editing import evaluate, add_key

                w.tracks.setCurrentRow(idx)
                w.seek(t)
                w.before()
                v = evaluate(o, t).copy()
                add_key(v, t)
                o["keys"] = v["keys"]
                w.redraw()
            return True
        a = x + (o["start"] - first) * k
        b = a + o["length"] * k
        mode = (
            "left"
            if abs(px - a) < min(9, (b - a) / 3)
            else "right"
            if abs(px - b) < min(9, (b - a) / 3)
            else "move"
        )
        hit = a - 2 <= px <= b + 2 and not o["locked"]
        w.tracks.viewport().setCursor(
            (Qt.SizeHorCursor if mode != "move" else Qt.OpenHandCursor)
            if hit
            else Qt.ArrowCursor
        )
        if e.type() == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
            w.tracks.setCurrentRow(idx)
            w.seek(t)
            if hit:
                self.drag = [o.copy(), px, mode, False]
            return True
        return False


def monitor_dock(w, dock):
    from PySide6.QtWidgets import QApplication

    w.timeline_dock = dock
    for key, step in ((Qt.Key_Left, -1), (Qt.Key_Right, 1)):
        shortcut = QShortcut(QKeySequence(key), dock)
        shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        shortcut.activated.connect(lambda delta=step: w.seek(w.t + delta))
    menu = w.workspace_menu = w.menuBar().addMenu("Workspace")
    menu.addAction(dock.toggleViewAction())
    toggle = menu.addAction("Detach timeline")
    toggle.setShortcut(QKeySequence("Ctrl+Shift+T"))

    def float_or_dock():
        dock.show()
        dock.setFloating(not dock.isFloating())
        if dock.isFloating():
            available = dock.screen().availableGeometry()
            dock.resize(
                min(available.width(), max(740, w.width() - 80)),
                min(available.height(), 440),
            )
        dock.raise_()

    toggle.triggered.connect(float_or_dock)
    dock.topLevelChanged.connect(
        lambda on: toggle.setText("Dock timeline" if on else "Detach timeline")
    )
    target = menu.addMenu("Send timeline to display")

    def move(screen):
        if screen not in QApplication.screens():
            return
        dock.show()
        if not dock.isFloating():
            float_or_dock()
        dock.winId()
        dock.windowHandle().setScreen(screen)
        r = screen.availableGeometry()
        dock.setGeometry(r.adjusted(24, 40, -24, -40))
        dock.raise_()

    def refresh():
        target.clear()
        for i, screen in enumerate(QApplication.screens(), 1):
            r = screen.availableGeometry()
            a = target.addAction(f"{i}   {screen.name()}   {r.width()} × {r.height()}")
            a.triggered.connect(lambda checked=False, s=screen: move(s))

    target.aboutToShow.connect(refresh)
    refresh()
    w.display_menu = target
    w.float_action = toggle
    w.monitor_menu = menu
