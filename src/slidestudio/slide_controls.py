"""Slide layout gallery and on-canvas text editing."""

from shiboken6 import isValid
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from .domain import layer, slide, duplicate
from .handles import active, evaluate, lens, rect, transform


def new_layout(w, name):
    source = w.s
    s = slide()
    s["bg"] = source["bg"]
    s["layers"] = duplicate(
        dict(source, layers=[o for o in source["layers"] if o.get("master")])
    )["layers"]
    for o in s["layers"]:
        o.update(start=0, offset=0, length=s["frames"])
    fg = "#ffffff" if QColor(s["bg"]).lightness() < 128 else "#17284b"

    def text(value, x, y, width, height, size):
        s["layers"].append(
            dict(layer(text=value), x=x, y=y, w=width, h=height, size=size, color=fg)
        )

    if name != "Blank":
        s["title"] = "Slide title"
        cover = name == "Title slide"
        text(s["title"], 140, 325 if cover else 95, 1640, 180, 100 if cover else 82)
        if cover:
            text("Subtitle", 140, 540, 1640, 145, 56)
        elif name == "Two columns":
            for x in (140, 1000):
                text("Add text here", x, 310, 780, 625, 48)
        elif name == "Title and content":
            text("Add your main point here", 140, 310, 1640, 625, 52)
    return s


def sidebar(w):
    panel = QWidget()
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(2)
    row = QHBoxLayout()
    layout.addLayout(row)
    layout.addWidget(w.inspector)
    w.add_slide_button = QPushButton("＋  New Slide")
    w.add_slide_button.setObjectName("primary")
    row.addWidget(w.add_slide_button, 1)
    choices = QPushButton("Layout")
    row.addWidget(choices)
    menu = w.slide_layouts = QMenu(choices)
    choices.setMenu(menu)
    w.pin = QPushButton("Pin")
    w.pin.setCheckable(True)
    w.pin.setToolTip("Keep this inspector tab when the ribbon changes")
    row.addWidget(w.pin)

    def insert(name):
        w.stop()
        s = new_layout(w, name)
        w.before()
        w.i += 1
        w.slides.insert(w.i, s)
        w.refresh()

    w.add_slide_button.clicked.connect(lambda: insert("Title and content"))
    for name in (
        "Title and content",
        "Title slide",
        "Two columns",
        "Title only",
        "Blank",
    ):
        pix = QPixmap(64, 40)
        pix.fill(QColor("#e4ebff"))
        with QPainter(pix) as p:
            p.setWindow(0, 0, 1920, 1080)
            for o in new_layout(w, name)["layers"]:
                if not o.get("master"):
                    p.fillRect(
                        rect(o), QColor("#3856c9" if o["size"] > 70 else "#9eb5ee")
                    )
        menu.addAction(QIcon(pix), name).triggered.connect(
            lambda checked=False, n=name: insert(n)
        )
    menu.addSeparator()
    menu.addAction("Duplicate current slide", lambda: w.change("copy"))
    menu.addAction("Video on new slide…", lambda: w.add_media(True))
    return panel


class InlineText(QPlainTextEdit):
    def __init__(self, w, obj, bounds):
        super().__init__(w.canvas)
        self.w, self.obj, self.page = w, obj, w.s
        self.done = False
        self.setAccessibleName("Edit slide text")
        self.setPlainText(obj["text"])
        size = max(14, round(obj["size"] * w.canvas.scale))
        self.setStyleSheet(
            f'QPlainTextEdit {{background: white; color: #152648; border: 2px solid #3765ed; font: bold {size}px "DejaVu Sans";}}'
        )
        from .typography import apply

        apply(self.document(), obj)
        self.setGeometry(bounds.adjusted(-3, -3, 3, 3).intersected(w.canvas.rect()))
        self.show()
        self.setFocus()
        self.selectAll()
        QApplication.instance().installEventFilter(self)
        w.statusBar().showMessage(
            "Enter for a new line   •   Ctrl+Enter to apply   •   Esc to cancel"
        )

    def eventFilter(self, watched, event):
        if event.type() == QEvent.MouseButtonPress and isinstance(watched, QWidget):
            if (
                watched is not self
                and not self.isAncestorOf(watched)
                and watched.window() is self.window()
            ):
                self.finish()
        return super().eventFilter(watched, event)

    def event(self, event):
        if event.type() == QEvent.ShortcutOverride:
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if (
            event.key() in (Qt.Key_B, Qt.Key_I, Qt.Key_U)
            and event.modifiers() == Qt.ControlModifier
        ):
            from .typography import decorate

            decorate(self, event.key())
            return
        if event.key() == Qt.Key_S and event.modifiers() == Qt.ControlModifier:
            self.finish()
            self.w.save()
            return
        if event.key() == Qt.Key_Escape:
            self.finish(False)
        elif (
            event.key() in (Qt.Key_Return, Qt.Key_Enter)
            and event.modifiers() & Qt.ControlModifier
        ):
            self.finish()
        else:
            super().keyPressEvent(event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if event.reason() != Qt.PopupFocusReason:
            self.finish()

    def finish(self, apply=True):
        if self.done or not isValid(self.w):
            return
        self.done = True
        self.w.canvas.editor = None
        QApplication.instance().removeEventFilter(self)
        value = self.toPlainText()
        self.hide()
        self.deleteLater()
        w, o = self.w, self.obj
        w.statusBar().clearMessage()
        from .typography import capture

        runs = capture(self.document())
        if (
            apply
            and w.s is self.page
            and not o["locked"]
            and (value != o["text"] or runs != o.get("runs", []))
        ):
            w.before()
            if o["text"] == w.s["title"] and value.strip():
                w.s["title"] = value.strip().splitlines()[0][:80]
            o["text"] = value
            if runs:
                o["runs"] = runs
            else:
                o.pop("runs", None)
            w.redraw()


def edit_text(w, event):
    w.stop()
    w.handles.drag = None
    pos = w.point(event)
    for index in reversed(range(len(w.layers))):
        o = w.layers[index]
        if not active(o, w.t):
            continue
        v = evaluate(o, w.t)
        tr = transform(v, w.t) * lens(w, o)
        if not rect(v).contains(tr.inverted()[0].map(pos)):
            continue
        if o["kind"] != "Text" or o["locked"]:
            return
        w.tracks.setCurrentRow(index)
        bounds = tr.mapRect(rect(v))
        bounds.moveTopLeft(w.canvas.origin + bounds.topLeft() * w.canvas.scale)
        bounds.setSize(bounds.size() * w.canvas.scale)
        w.canvas.editor = InlineText(w, o, bounds.toAlignedRect())
        return


def equation_editor(w, latex, initial):
    from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel

    dialog = QDialog(w)
    dialog.setWindowTitle("LaTeX equation" if latex else "MathText equation")
    dialog.resize(840, 430)
    dialog.setSizeGripEnabled(True)
    layout = QVBoxLayout(dialog)
    layout.addWidget(
        QLabel("Paste one math expression. Line breaks are combined when rendering.")
    )
    box = QPlainTextEdit(initial)
    box.setStyleSheet(
        "QPlainTextEdit { font: 19px 'DejaVu Sans Mono'; padding: 12px; }"
    )
    box.setAccessibleName("Equation source")
    box.setTabChangesFocus(True)
    layout.addWidget(box, 1)
    row = QHBoxLayout()
    layout.addLayout(row)
    for title, fn in (
        ("Paste", box.paste),
        ("Select all", box.selectAll),
        ("Clear", box.clear),
    ):
        button = QPushButton(title)
        button.setAutoDefault(False)
        button.clicked.connect(fn)
        row.addWidget(button)
    row.addStretch()
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText("Apply equation")
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    row.addWidget(buttons)
    box.selectAll()
    box.setFocus()
    ok = dialog.exec()
    text = box.toPlainText().strip()
    for start, end in [(r"\[", r"\]"), (r"\(", r"\)"), ("$$", "$$"), ("$", "$")]:
        if text.startswith(start) and text.endswith(end):
            text = text[len(start) : -len(end)].strip()
            break
    return " ".join(text.splitlines()).replace("\t", " "), ok
