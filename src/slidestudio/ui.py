from .speech import outdated
import math
import hashlib
from PySide6.QtWidgets import *
from PySide6.QtGui import *
from PySide6.QtCore import *
from .domain import project, slide, duplicate


class Canvas(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.zoom = 100
        self.wheel_delta = 0
        self.pan = QPointF()
        self.drag_pan = None
        self.setMinimumSize(320, 180)
        self.setAcceptDrops(True)

    def dragEnterEvent(self,e):
        if e.source() is getattr(self.win,"library",None) and e.mimeData().hasFormat("application/x-studio-asset"):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dropEvent(self,e):
        if e.source() is self.win.library and e.mimeData().hasFormat("application/x-studio-asset"):
            from .media_bin import place
            place(self.win,bytes(e.mimeData().data("application/x-studio-asset")).decode(),self.win.point(e))
            e.acceptProposedAction()
        else:
            e.ignore()


    def fit_scale(self):
        margin = 36 if getattr(self, "rulers", False) else (12 if self.height() < 540 else 22)
        return min((self.width() - margin) / 1920, (self.height() - margin) / 1080)

    def sync_view(self):
        self.scale = self.fit_scale() * self.zoom / 100
        dx = (self.width() - 1920 * self.scale) / 2
        dy = (self.height() - 1080 * self.scale) / 2
        # Center each axis that fits. On larger axes stop at the slide edge.
        self.pan = QPointF(
            max(dx, min(-dx, self.pan.x())) if dx < 0 else 0,
            max(dy, min(-dy, self.pan.y())) if dy < 0 else 0,
        )
        self.origin = QPointF(dx, dy) + self.pan

    def center_view(self):
        self.pan = QPointF()
        self.drag_pan = None
        self.wheel_delta = 0
        self.sync_view()
        self.update()

    def zoom_to(self, value, pointer=None):
        value = max(30, min(300, value))
        if pointer is not None and value > 100:
            # Scale about the mouse even if several events precede a repaint.
            center = QPointF(self.width() / 2, self.height() / 2)
            delta = pointer - center
            self.pan = delta - (delta - self.pan) * (value / self.zoom)
        else:
            self.pan = QPointF()
            if pointer is None:
                self.wheel_delta = 0
        self.zoom = value
        self.sync_view()
        if hasattr(self, "zoom_slider"):
            with QSignalBlocker(self.zoom_slider):
                self.zoom_slider.setValue(value)
            self.win.zoom_label.setText("Fit 100%" if value == 100 else f"{value}%")
        self.update()

    def wheelEvent(self, e):
        if getattr(self, "editor", None) is not None or e.buttons():
            e.ignore()
            return
        delta = e.angleDelta().y() or 2 * e.pixelDelta().y()
        if not delta:
            e.ignore()
            return
        if e.phase() == Qt.ScrollBegin or self.wheel_delta * delta < 0:
            self.wheel_delta = 0
        self.wheel_delta += delta
        steps = int(self.wheel_delta / 120)
        self.wheel_delta -= steps * 120
        if steps:
            step = 10 if e.modifiers() & Qt.ControlModifier else 5
            value = self.zoom + steps * step
            if min(value, self.zoom) < 100 < max(value, self.zoom):
                value = 100
            self.zoom_to(value, e.position())
        e.accept()

    def mouseDoubleClickEvent(self, event):
        from .slide_controls import edit_text

        if event.button() == Qt.LeftButton:
            edit_text(self.win, event)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(
            self.rect(),
            QColor("#232323" if getattr(self.win, "dark", False) else "#dfe5ef"),
        )
        self.sync_view()
        p.translate(self.origin)
        p.scale(self.scale, self.scale)
        self.win.draw(p)
        if getattr(self, "grid", False):
            p.setPen(QPen(QColor(125, 140, 146, 100), 1 / self.scale, Qt.DotLine))
            for x in range(0, 1920, 80):
                p.drawLine(x, 0, x, 1080)
            for y in range(0, 1080, 80):
                p.drawLine(0, y, 1920, y)
        if getattr(self, "rulers", False):
            p.save()
            p.resetTransform()
            p.setPen(QColor("#939393"))
            for x in range(0, 1921, 200):
                p.drawText(round(self.origin.x() + x * self.scale), 14, str(x))
            for y in range(0, 1081, 200):
                p.drawText(1, round(self.origin.y() + y * self.scale), str(y))
            p.restore()
        if hasattr(self.win, "handles"):
            self.win.handles.draw(p)
        drawing = getattr(self.win, "drawing", None)
        if drawing and drawing.spot is not None:
            from .render import lens_effect

            w = self.win
            lens_effect(p, drawing.tool, drawing.spot, w.s, w.data, w.root, w.t, w.decoder)
        p.end()


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.resize(1320, 840)
        self.data = project()
        self.i = 0
        self.bar = self.addToolBar("Studio")
        self.bar.setMovable(False)
        self.bar.addWidget(QLabel("  ◩  SlideStudio     "))
        for name, fn, key in [
            ("New slide", lambda: self.change("new"), "Ctrl+M"),
            ("Duplicate", lambda: self.change("copy"), "Ctrl+D"),
            ("Remove", lambda: self.change("remove"), ""),
            ("↑", lambda: self.change("up"), "Alt+Up"),
            ("↓", lambda: self.change("down"), "Alt+Down"),
        ]:
            self.action(name, fn, key)
        from .workspace import Navigator

        self.nav = Navigator()
        self.canvas = Canvas(self)
        self.setCentralWidget(self.canvas)
        self.props = QFormLayout()
        w = QWidget()
        w.setLayout(self.props)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(w)
        scroll.setMinimumWidth(278)
        self.timeline = QVBoxLayout()
        t = QWidget()
        t.setLayout(self.timeline)
        for name, widget, area in [
            ("Slides", self.nav, Qt.LeftDockWidgetArea),
            ("Properties", scroll, Qt.RightDockWidgetArea),
            ("Timeline", t, Qt.BottomDockWidgetArea),
        ]:
            dock = QDockWidget(name, self)
            dock.setWidget(widget)
            self.addDockWidget(area, dock)
        self.nav.currentRowChanged.connect(self.select)
        self.setStyleSheet(
            """QMainWindow,QDockWidget,QWidget{background:#f7f9fc;color:#243452;font:14px 'DejaVu Sans'} QToolBar{background:#152442;spacing:5px;padding:9px} QToolButton,QToolBar QLabel{background:#152442;color:white;padding:4px;font-weight:bold;font-size:13px} QToolButton:hover,QPushButton:hover{background:#436fe7;color:white} QDockWidget::title{background:#e7edf6;padding:9px;font-weight:bold} QListWidget,QLineEdit,QSpinBox,QComboBox,QPushButton,QTextEdit{background:white;border:1px solid #d4ddec;border-radius:5px;padding:5px} QListWidget::item{padding:7px} QListWidget::item:selected{background:#dce7ff;color:#214fbb}"""
        )
        self.refresh()

    def action(self, name, fn, key=""):
        a = self.bar.addAction(name)
        a.triggered.connect(lambda: fn())
        if key:
            a.setShortcut(key)
        return a

    @property
    def slides(self):
        return self.data["slides"]

    @property
    def s(self):
        return self.slides[self.i]

    def change(self, op):
        self.before()
        a = self.slides
        i = self.i
        if op == "remove":
            a.pop(i)
            if not a:
                a.append(slide())
            self.i = min(i, len(a) - 1)
        elif op in ("new", "copy"):
            a.insert(i + 1, slide() if op == "new" else duplicate(self.s))
            self.i += 1
        else:
            j = max(0, min(len(a) - 1, i + (1 if op == "down" else -1)))
            a.insert(j, a.pop(i))
            self.i = j
        self.refresh()

    def refresh(self):
        self.nav.blockSignals(True)
        self.nav.clear()
        for n, s in enumerate(self.slides):
            state = (
                "Voice"
                if any(o.get("narration") for o in s["layers"])
                else ("Script" if s.get("notes") else "")
            )
            if any(outdated(o, s, self.data) for o in s["layers"]):
                state = "Outdated"
            section = s.get("section", "")
            if s.get("omit"):
                state = "Skipped"
            self.nav.addItem(
                (section[:18] + "  /  " if section else "")
                + f"{n + 1:02}   {s['title'][:22]}\n{s['frames'] / 30:.1f}s   {state}"
            )
        self.nav.setCurrentRow(self.i)
        self.nav.blockSignals(False)
        self.select(self.i)

    def select(self, i):
        if i < 0:
            return
        self.i = i
        self.statusBar().showMessage(
            "1920 × 1080     •     30 fps"
        )
        self.canvas.update()


from .domain import layer, deepcopy
from . import persistence as db
from .render import paint
from pathlib import Path
import tempfile, shutil


class Editor(Window):
    def __init__(self):
        self.ready = False
        self.dirty = False
        self.undo_stack = []
        self.redo_stack = []
        self.root = db.draft()
        self.saved = False
        self.t = 0
        self.index = -1
        self.decoder = None
        super().__init__()
        self.setWindowTitle("New lecture")
        for group, items in {
            "File": [
                ("New", self.new, "Ctrl+N"),
                ("Open", self.open_project, "Ctrl+O"),
                ("Save", self.save, "Ctrl+S"),
                ("Save as", self.save_as, "Ctrl+Shift+S"),
            ],
            "Edit": [
                ("Undo", lambda: self.history(False), "Ctrl+Z"),
                ("Redo", lambda: self.history(True), "Ctrl+Shift+Z"),
                ("Delete layer", self.remove, "Delete"),
            ],
            "View": [
                (a.windowTitle(), a.show, "") for a in self.findChildren(QDockWidget)
            ],
        }.items():
            menu = self.menuBar().addMenu(group)
            for label, fn, key in items:
                act = menu.addAction(label)
                act.triggered.connect(lambda checked=False, f=fn: f())
                if key:
                    act.setShortcut(key)
        self.bar.addSeparator()
        for k in ("Text", "Rectangle", "Ellipse"):
            self.action(k, lambda k=k: self.insert(layer(k)))
        self.action("Image", self.import_image)
        self.action("Save", self.save)
        self.fields = {}

        def field(key, label, widget, signal):
            self.fields[key] = widget
            self.props.addRow(label, widget)
            signal.connect(lambda *args: self.edit(key))

        a = QLineEdit()
        field("title", "Slide", a, a.editingFinished)
        for k, lo, hi in [
            ("frames", 1, 10800000),
            ("x", -5000, 5000),
            ("y", -5000, 5000),
            ("w", 1, 8000),
            ("h", 1, 8000),
            ("rotation", -360, 360),
            ("size", 1, 600),
            ("start", 0, 10800000),
            ("length", 1, 10800000),
            ("offset", 0, 10800000),
            ("gain", 0, 400),
        ]:
            a = QSpinBox()
            a.setRange(lo, hi)
            a.setKeyboardTracking(False)
            field(
                k,
                dict(frames="Slide frames", offset="Source in", gain="Gain %", w="Width", h="Height", rotation="Rotation °", size="Font size", start="Start frame", length="Duration (f)").get(
                    k, k.title()
                ),
                a,
                a.valueChanged,
            )
        a = QLineEdit()
        field("text", "Text", a, a.editingFinished)
        for k in ("hidden", "locked", "mute"):
            a = QCheckBox()
            field(k, k.title(), a, a.toggled)
        for label, fn in [
            ("Background", lambda: self.color(True)),
            ("Layer color", lambda: self.color(False)),
            ("Raise", lambda: self.move(1)),
            ("Lower", lambda: self.move(-1)),
        ]:
            a = QPushButton(label)
            a.clicked.connect(lambda checked=False, f=fn: f())
            self.props.addRow(a)
        self.tracks = QListWidget()
        self.tracks.setMinimumHeight(95)
        self.tracks.setItemDelegate(TrackDelegate(self))
        self.tracks.setMaximumHeight(130)
        self.tracks.currentRowChanged.connect(self.pick)
        self.timeline.addWidget(self.tracks)
        self.nav.setIconSize(QSize(114, 64))
        self.nav.setMinimumWidth(246)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.setWordWrap(True)
        from .handles import Handles

        self.handles = Handles(self)
        self.canvas.mousePressEvent = self.handles.press
        self.canvas.mouseMoveEvent = self.handles.move
        self.canvas.mouseReleaseEvent = self.handles.release
        self.canvas.setMouseTracking(True)
        self.canvas.setToolTip(
            "Scroll to zoom • Middle-drag to pan • Ctrl+0 to fit and center.\nShift-click to select several objects. Drag corners to resize or the top circle to rotate. Alt bypasses snapping."
        )
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.backup)
        self.timer.start(20000)
        self.ready = True
        self.refresh()

    def draw(self, p):
        paint(p, self.s, self.data, self.root, self.t, -1, self.decoder)

    @property
    def layers(self):
        return self.s["layers"]

    @property
    def obj(self):
        return self.layers[self.index] if 0 <= self.index < len(self.layers) else None

    def refresh(self):
        super().refresh()
        if self.ready:
            old = getattr(self, "thumb_cache", {})
            self.thumb_cache = {}
            for i, s in enumerate(self.slides):
                key = (
                    self.root,
                    s["id"],
                    hashlib.blake2b(
                        repr(s["layers"]).encode(), digest_size=16
                    ).digest(),
                    s["bg"],
                    s.get("dip"),
                )
                if key in old:
                    self.thumb_cache[key] = old[key]
                    self.nav.item(i).setIcon(old[key])
                    continue
                pix = QPixmap(144, 81)
                p = QPainter(pix)
                p.scale(0.075, 0.075)
                paint(p, s, self.data, self.root, 0)
                p.end()
                self.thumb_cache[key] = QIcon(pix)
                self.nav.item(i).setIcon(self.thumb_cache[key])
            from .workspace import refresh

            refresh(self)

    def select(self, i):
        super().select(i)
        if not self.ready or i < 0:
            return
        self.t = 0
        self.sync(len(self.layers) - 1)

    def sync(self, index):
        self.tracks.blockSignals(True)
        self.tracks.clear()
        for o in self.layers:
            self.tracks.addItem(
                f"{o['kind']}   ·   {o['start'] / 30:.2f} – {(o['start'] + o['length']) / 30:.2f} s      {o['text'][:40]}"
            )
        if hasattr(self, "voice_ranges"):
            self.voice_ranges.refresh()
        self.tracks.setCurrentRow(index)
        self.tracks.blockSignals(False)
        self.pick(index)

    def pick(self, index):
        self.index = index
        if hasattr(self, "handles"):
            self.handles.select()
        for k, a in self.fields.items():
            target = self.s if k in ("title", "frames") else self.obj
            a.setEnabled(bool(target))
            a.blockSignals(True)
            if isinstance(a, QLineEdit):
                a.setText(target[k] if target else "")
            elif isinstance(a, QCheckBox):
                a.setChecked(bool(target and target[k]))
            elif target:
                a.setValue(target[k])
            a.blockSignals(False)
        self.canvas.update()

    def edit(self, k):
        a = self.fields[k]
        value = (
            a.text()
            if isinstance(a, QLineEdit)
            else a.isChecked()
            if isinstance(a, QCheckBox)
            else a.value()
        )
        target = self.s if k in ("title", "frames") else self.obj
        if not target or value == target[k]:
            return
        if target.get("locked") and k != "locked":
            return self.pick(self.index)
        if (
            k == "frames"
            and value < target[k]
            and any(o["start"] + o["length"] > value for o in self.layers)
        ):
            if (
                QMessageBox.question(
                    self, "Shorten slide", "Some layers will be cut off. Continue?"
                )
                != QMessageBox.Yes
            ):
                return self.pick(self.index)
        self.before()
        if k == "text":
            target.pop("runs", None)
        target[k] = value
        if k == "frames":
            for item in self.layers:
                if item.get("deck"):
                    item["length"] = max(1, value - item["start"])
        self.redraw()

    def redraw(self):
        i, t = self.index, self.t
        self.refresh()
        self.t = min(t, self.s["frames"] - 1)
        self.sync(i)

    def point(self, e):
        return (e.position() - self.canvas.origin) / self.canvas.scale

    def snapshot(self):
        return deepcopy(self.data), self.i

    def before(self):
        count = sum(1 + len(s["layers"]) for s in self.slides)
        limit = min(60, max(2, 30000 // max(count, 1)))
        self.undo_stack = (self.undo_stack + [self.snapshot()])[-limit:]
        self.redo_stack.clear()
        self.dirty = True

    def history(self, redo):
        a, b = self.redo_stack, self.undo_stack
        if not redo:
            a, b = b, a
        if a:
            b.append(self.snapshot())
            self.data, self.i = a.pop()
            self.dirty = True
            self.refresh()

    def move(self, step):
        j = self.index + step
        if self.obj and not self.obj["locked"] and 0 <= j < len(self.layers):
            self.before()
            self.layers.insert(j, self.layers.pop(self.index))
            self.index = j
            self.redraw()

    def remove(self):
        if hasattr(self, "voice_ranges") and self.voice_ranges.selected:
            return self.voice_ranges.edit("delete")
        if self.obj and not self.obj["locked"]:
            self.before()
            self.layers.pop(self.index)
            self.refresh()

    def color(self, bg):
        if not bg and (not self.obj or self.obj["locked"]):
            return
        if not bg and self.obj["kind"] in ("Rectangle", "Ellipse"):
            from .shape_format import apply
            return apply(self, "Shape Fill")
        c = QColorDialog.getColor(parent=self)
        if c.isValid():
            self.before()
            (self.s if bg else self.obj)["bg" if bg else "color"] = c.name()
            self.redraw()

    def insert(self, o):
        self.before()
        o["length"] = self.s["frames"]
        self.layers.append(o)
        self.refresh()

    def import_image(self):
        name = QFileDialog.getOpenFileName(
            self, "Image", "", "Images (*.png *.jpg *.jpeg *.svg *.webp)"
        )[0]
        if not name:
            return
        try:
            im = QImage(name)
            if im.isNull():
                raise ValueError("Cannot decode image")
            size = im.size().scaled(1200, 800, Qt.KeepAspectRatio)
            o = layer("Image", Path(name).name)
            o.update(
                w=size.width(),
                h=size.height(),
                y=100,
                asset=db.ingest(self.root, Path(name), self.data, {}),
            )
            self.insert(o)
        except Exception as e:
            self.error(e)

    def error(self, e):
        from .diagnostic_log import editor_error

        editor_error(e)
        QMessageBox.warning(self, "SlideStudio", str(e))

    def confirm(self):
        if not self.dirty:
            return True
        choice = QMessageBox.question(
            self,
            "Unsaved changes",
            "Save before leaving?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
        )
        return (
            choice == QMessageBox.Discard or choice == QMessageBox.Save and self.save()
        )

    def closeEvent(self, e):
        if not self.confirm():
            e.ignore()
        else:
            db.dismiss(self.root)

    def reset(self, d, root, saved):
        if self.root != root:
            db.dismiss(self.root)
        self.data, self.root, self.saved = d, root, saved
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.i = 0
        self.dirty = False
        self.setWindowTitle(root.name if saved else d["title"])
        self.refresh()
        if saved:
            from .welcome import remember

            remember(root, self)

    def new(self):
        if self.confirm():
            self.reset(project(), db.draft(), False)

    def open_project(self):
        from .recording_folders import parent_path

        if not self.confirm():
            return
        name = QFileDialog.getOpenFileName(
            self, "Open project", str(parent_path(getattr(self, "workspace", None))),
            "Project (manifest.json)",
        )[0]
        if not name:
            return
        self.open_path(name, confirmed=True)

    def open_path(self, name, confirmed=False):
        if any(
            doc is not self and doc.root.resolve() == Path(name).parent.resolve()
            for doc in getattr(self, "documents", [])
        ):
            return self.error("This project is already open in another tab.")
        if not confirmed and not self.confirm():
            return
        try:
            path = Path(name)
            restore = False
            if db.marker(path.parent).exists():
                try:
                    recovery, recovered = db.recoverable(path.parent)
                except ValueError:
                    pass
                else:
                    if recovery.stat().st_mtime_ns > path.stat().st_mtime_ns:
                        restore = (
                            QMessageBox.question(
                                self,
                                "Recovery",
                                f"Open newer autosave ({recovery.name})?",
                            )
                            == QMessageBox.Yes
                        )
            if restore:
                d = recovered
            else:
                try:
                    d = db.read(path)
                except (ValueError, KeyError, TypeError, AttributeError) as exc:
                    for previous in db.versions(path.parent):
                        try:
                            d = db.read(previous)
                        except (
                            OSError,
                            ValueError,
                            KeyError,
                            TypeError,
                            AttributeError,
                        ):
                            continue
                        if (
                            QMessageBox.question(
                                self,
                                "Damaged project",
                                f"Open {previous.name} as an unsaved recovery?",
                            )
                            == QMessageBox.Yes
                        ):
                            restore = True
                            break
                        return
                    else:
                        raise exc
            db.prepare(path.parent)
            self.reset(d, path.parent, True)
            self.dirty = restore
        except Exception as e:
            self.error(e)

    def save_as(self):
        from .slide_io import save_as

        return save_as(self)

    def save(self, copy=False, *, destination=None, choose_parent=False):
        allocated = None
        try:
            root = self.root
            if copy or not self.saved:
                if destination:
                    root = Path(destination)
                else:
                    from .recording_folders import allocate, project_directory

                    parent = project_directory(getattr(self, "workspace", None))
                    if copy or choose_parent:
                        name = QFileDialog.getExistingDirectory(
                            self, "Choose where to create the project folder", str(parent)
                        )
                        if not name:
                            return False
                        parent = Path(name)
                    if parent.resolve().is_relative_to((self.root / "assets").resolve()):
                        raise ValueError("Save outside the source assets folder.")
                    root = allocated = allocate(parent, self.data["title"])
                if root.resolve().is_relative_to((self.root / "assets").resolve()):
                    raise ValueError("Save outside the source assets folder.")
                if any(root.iterdir()):
                    raise ValueError("Choose an empty directory")
                if (self.root / "assets").exists():
                    shutil.copytree(self.root / "assets", root / "assets")
            db.prepare(root)
            db.commit(root, self.data)
            db.dismiss(self.root)
            self.root = root
            self.saved = True
            from .welcome import remember

            remember(root, self)
            self.dirty = False
            self.setWindowTitle(root.name)
            self.statusBar().showMessage("Saved to " + str(root))
            return True
        except Exception as e:
            if allocated is not None and not (allocated / "manifest.json").exists():
                shutil.rmtree(allocated, ignore_errors=True)
            self.error(e)
        return False

    def backup(self):
        if self.dirty:
            try:
                db.checkpoint(self.root, self.data)
                self.statusBar().showMessage(
                    "Recovery copy updated • Ctrl+S to save a version", 3000
                )
            except Exception as e:
                from .diagnostic_log import failure

                failure("Save recovery copy", e)
                self.statusBar().showMessage(str(e))


class TrackDelegate(QStyledItemDelegate):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self, option, index):
        return QSize(100, 29)

    def paint(self, p, option, index):
        w = self.editor
        if index.row() >= len(w.layers):
            return
        o = w.layers[index.row()]
        r = option.rect
        p.save()
        p.setClipRect(r)
        if index.row() == w.index:
            p.fillRect(r, QColor("#eef3ff"))
        p.setPen(QColor("#243452"))
        p.drawText(r.adjusted(6, 0, 0, 0), Qt.AlignVCenter, index.data()[:33])
        x = r.left() + min(320, r.width() // 3)
        k = (r.right() - x) / w.s["frames"]
        p.fillRect(x, r.top(), r.right() - x, 29, QColor("#f0f3fa"))
        p.fillRect(
            QRectF(x + k * o["start"], r.top() + 3, k * o["length"], 23),
            QColor(
                "#a4dcd6"
                if o["kind"] == "Audio"
                else "#aec6ff"
                if index.row() == w.index
                else "#d3dff8"
            ),
        )
        peaks = getattr(w, "peaks", {}).get(o["asset"])
        if peaks and o["kind"] == "Audio" and k > 0:
            p.setPen(QColor("#176961"))
            for px in range(
                int(k * o["start"]),
                min(r.right() - x, math.ceil(k * (o["start"] + o["length"]))),
            ):
                a = o["offset"] + max(0, int(px / k) - o["start"])
                b = min(
                    o["offset"] + o["length"],
                    max(a + 1, o["offset"] + int((px + 1) / k) - o["start"]),
                )
                amp = round(11 * (max(peaks[a:b], default=0) / 255) ** 0.5)
                p.drawLine(x + px, r.top() + 14 - amp, x + px, r.top() + 14 + amp)
        p.fillRect(round(x + k * w.t), r.top(), 2, 29, QColor("#ed5353"))
        p.restore()
