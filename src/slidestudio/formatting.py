"""Slide typography controls and the inline selection toolbar."""

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QFontComboBox,
    QFrame,
    QHBoxLayout,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import typography


def row(parent):
    box = QHBoxLayout()
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(3)
    parent.addLayout(box)
    return box


def control(layout, name, label, callback):
    b = QToolButton()
    b.setAccessibleName(name)
    b.setToolTip(name)
    b.setText(label)
    b.setFixedSize(31, 26)
    b.setObjectName("formatButton")
    b.setFocusPolicy(Qt.NoFocus)
    b.clicked.connect(lambda: callback())
    layout.addWidget(b)
    return b


def floating(editor):
    bar = QFrame(editor.w.canvas)
    bar.setObjectName("selectionTools")
    layout = QHBoxLayout(bar)
    layout.setContentsMargins(4, 4, 4, 4)
    layout.setSpacing(3)
    for name, label, key in [
        ("Bold", "B", Qt.Key_B),
        ("Italic", "I", Qt.Key_I),
        ("Underline", "U", Qt.Key_U),
    ]:
        b = control(layout, name, label, lambda k=key: typography.decorate(editor, k))
        b.setStyleSheet(
            {
                "B": "font-weight:bold",
                "I": "font-style:italic",
                "U": "text-decoration:underline",
            }[label]
        )
    control(layout, "Clear emphasis", "Tx", lambda: typography.clear(editor))
    bar.setFocusProxy(editor)
    for tool in bar.findChildren(QToolButton):
        tool.setFocusProxy(editor)
    bar.adjustSize()

    def position():
        if editor.done or not editor.textCursor().hasSelection():
            bar.hide()
            return
        point = editor.geometry().topLeft() + editor.cursorRect().topLeft()
        bar.move(
            max(0, min(point.x(), editor.w.canvas.width() - bar.width())),
            max(0, point.y() - bar.height() - 5),
        )
        bar.show()
        bar.raise_()

    editor.selectionChanged.connect(position)
    position()
    return bar


class FormatBar(QWidget):
    def __init__(self, w):
        super().__init__()
        self.w = w
        stack = QVBoxLayout(self)
        stack.setContentsMargins(5, 3, 5, 3)
        stack.setSpacing(3)
        top = row(stack)
        self.family = QFontComboBox()
        self.family.setFixedSize(166, 28)
        self.family.setAccessibleName("Font family")
        self.family.activated.connect(
            lambda _: self.set_value(family=self.family.currentFont().family())
        )
        top.addWidget(self.family)
        self.size = QSpinBox()
        self.size.setAccessibleName("Font size")
        self.size.setRange(1, 600)
        self.size.setKeyboardTracking(False)
        self.size.setFixedSize(71, 28)
        self.size.valueChanged.connect(lambda v: self.set_value(size=v))
        top.addWidget(self.size)
        self.spacing = QComboBox()
        self.spacing.setAccessibleName("Line spacing")
        self.spacing.setToolTip("Line spacing")
        for n in (100, 115, 125, 150, 175, 200):
            self.spacing.addItem(f"{n / 100:g}×", n)
        self.spacing.setFixedSize(80, 28)
        self.spacing.activated.connect(
            lambda i: self.set_value(spacing=self.spacing.itemData(i))
        )
        top.addWidget(self.spacing)
        bottom = row(stack)
        self.toggles = {}
        for name, label in [
            ("Bold", "B"),
            ("Italic", "I"),
            ("Underline", "U"),
            ("Left", "Left"),
            ("Center", "Center"),
            ("Right", "Right"),
            ("Bullets", "• ≡"),
        ]:
            b = control(bottom, name, label, w.commands[name].trigger)
            if name != "Bullets":
                b.setCheckable(True)
                self.toggles[name] = b
            if name in ("Left", "Center", "Right"):
                b.setFixedWidth(54)
            else:
                b.setStyleSheet(
                    {
                        "B": "font-weight:bold",
                        "I": "font-style:italic",
                        "U": "text-decoration:underline",
                    }.get(label, "")
                )
        self.color = control(bottom, "Text color", "A", self.choose_color)
        self.sync()

    def choose_color(self):
        c = QColorDialog.getColor(QColor(self.w.obj["color"]), self.w, "Text color")
        if c.isValid():
            self.set_value(color=c.name())

    def set_value(self, **change):
        from .workspace import edit

        if self.w.obj and self.w.obj["kind"] == "Text" and not self.w.obj["locked"]:
            edit(self.w, **change)

    def sync(self):
        o = self.w.obj or {}
        active = o.get("kind") == "Text" and not o.get("locked")
        self.setEnabled(active)
        if not active:
            return
        with (
            QSignalBlocker(self.size),
            QSignalBlocker(self.family),
            QSignalBlocker(self.spacing),
        ):
            self.family.setCurrentFont(QFont(o.get("family", "DejaVu Sans")))
            self.size.setValue(o["size"])
            self.spacing.setCurrentIndex(self.spacing.findData(o.get("spacing", 100)))
        for name, b in self.toggles.items():
            b.setChecked(
                o.get("align", "Left") == name
                if name in ("Left", "Center", "Right")
                else o.get(name.lower(), name == "Bold")
            )
        self.color.setStyleSheet(
            "font-weight:bold;border-bottom:4px solid " + QColor(o["color"]).name()
        )
