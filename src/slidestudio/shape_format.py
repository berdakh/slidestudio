"""Shared shape actions for the ribbon, inspector and canvas menu."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
    QGridLayout,
    QInputDialog,
    QSizePolicy,
    QToolButton,
    QWidget,
)

ACTIONS = ("Shape Fill", "No Fill", "Outline Color", "No Outline", "Line Width")
DEFAULT_WIDTH = 6


def supported(o):
    return o is not None and o["kind"] in ("Rectangle", "Ellipse")


def style(o):
    return {
        "no_fill": o.get("no_fill", False),
        "outline_color": o.get("outline_color", o["color"]),
        "outline_width": o.get("outline_width", 0),
    }


def apply(w, name):
    obj = w.obj
    if not supported(obj) or obj["locked"]:
        return
    targets = [o for o in w.handles.objects() if supported(o) and not o["locked"]]
    if obj not in targets:
        targets = [obj]
    if name == "No Outline" and any(o.get("no_fill") for o in targets):
        return w.statusBar().showMessage(
            "Choose Shape Fill before removing the outline.", 4000
        )
    if name in ("Shape Fill", "Outline Color"):
        current = obj["color"] if name == "Shape Fill" else style(obj)["outline_color"]
        color = QColorDialog.getColor(QColor(current), w, name)
        if not color.isValid():
            return
    if name == "Line Width":
        width, ok = QInputDialog.getInt(
            w,
            name,
            "Outline width in slide pixels",
            obj.get("outline_width") or DEFAULT_WIDTH,
            1,
            64,
        )
        if not ok:
            return
    changes = []
    for o in targets:
        values = style(o)
        if name == "No Fill":
            values["no_fill"] = True
        elif name == "Shape Fill":
            values.update(color=color.name(), no_fill=False)
        elif name == "Outline Color":
            values["outline_color"] = color.name()
        if name == "No Outline":
            values["outline_width"] = 0
        elif name == "Line Width":
            values["outline_width"] = width
        elif name != "Shape Fill" and not values["outline_width"]:
            values["outline_width"] = DEFAULT_WIDTH
        if any(o.get(k) != v for k, v in values.items()):
            changes.append((o, values))
    if changes:
        ids = w.handles.ids.copy()
        w.before()
        for o, values in changes:
            o.update(values)
        w.redraw()
        w.handles.ids = ids


def inspector(w):
    panel = QWidget()
    layout = QGridLayout(panel)
    layout.setContentsMargins(0, 0, 0, 0)
    for i, name in enumerate(ACTIONS):
        button = QToolButton()
        button.setDefaultAction(w.commands[name])
        button.setToolButtonStyle(Qt.ToolButtonTextOnly)
        button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout.addWidget(button, i // 2, i % 2, 1, 2 if name == "Line Width" else 1)
    w.props.insertRow(1, panel)
    return panel
