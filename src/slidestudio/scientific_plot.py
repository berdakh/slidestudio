"""Editable plots with a small numeric grammar and stored samples."""

import ast
import math
import operator

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from .domain import layer

FUNCTIONS = {
    k: getattr(math, k) for k in ("sin", "cos", "tan", "exp", "sqrt", "log", "log10")
}
FUNCTIONS["abs"] = abs
OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: math.pow,
}
PRESETS = {
    "Axes": "",
    "Function": "x^2",
    "Sine wave": "sin(2*pi*x)",
    "Damped wave": "exp(-abs(x))*cos(2*pi*x)",
    "Square wave": "sin(pi*x)/abs(sin(pi*x))",
    "Vector": "3, 2",
}


def numeric(node, x):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id in ("x", "pi", "e"):
        return {"x": x, "pi": math.pi, "e": math.e}[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return OPS[type(node.op)](numeric(node.left, x), numeric(node.right, x))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        return numeric(node.operand, x) * (-1 if isinstance(node.op, ast.USub) else 1)
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in FUNCTIONS
        and len(node.args) == 1
        and not node.keywords
    ):
        return FUNCTIONS[node.func.id](numeric(node.args[0], x))
    raise TypeError("Use x, pi, e, arithmetic, sin, cos, tan, sqrt, log, exp or abs.")


def plot(kind, expr, limit):
    if kind not in PRESETS or not 0.1 <= limit <= 1000 or len(expr) > 160:
        raise ValueError("Check the plot type, range and expression length.")
    points = []
    if kind == "Vector":
        x, y = map(float, expr.split(","))
        if not 0 < max(abs(x), abs(y)) <= limit or not math.isfinite(x + y):
            raise ValueError("Use nonzero coordinates inside the axis limits.")
        points = [[0, 0], [x, y]]
    elif kind != "Axes":
        node = ast.parse(expr.replace("^", "**"), mode="eval").body
        if sum(1 for _ in ast.walk(node)) > 75:
            raise ValueError("Simplify the expression.")
        for i in range(801):
            x = (i / 400 - 1) * limit
            try:
                y = numeric(node, x)
                points.append([x, y] if math.isfinite(y) and abs(y) <= limit else None)
            except (ValueError, ArithmeticError):
                points.append(None)
        if not any(points):
            raise ValueError("No visible samples. Try another range.")
    return {"kind": kind, "expression": expr, "limit": limit, "points": points}


def draw(p, r, spec, color):
    p.save()
    p.translate(r.topLeft())
    p.scale(r.width() / 1440, r.height() / 800)
    p.fillRect(QRectF(0, 0, 1440, 800), QColor("#f8fafc"))
    limit = spec["limit"]
    font = QFont("DejaVu Sans")
    font.setPixelSize(27)
    p.setFont(font)
    dx = 78 if spec["kind"] == "Vector" else 152
    for i in range(-4, 5):
        x, y = 720 + i * dx, 400 - i * 78
        p.setPen(QPen(QColor("#314966" if not i else "#d3deeb"), 3 if not i else 1))
        p.drawLine(x, 88, x, 712)
        p.drawLine(720 - 4 * dx, y, 720 + 4 * dx, y)
        p.setPen(QColor("#314966"))
        value = f"{limit * i / 4:g}"
        p.drawText(QRectF(x - 75, 720, 150, 48), Qt.AlignCenter, value)
        p.drawText(QRectF(608 - 4 * dx, y - 22, 100, 44), Qt.AlignCenter, value)
    p.drawText(
        QRectF(130, 18, 1180, 50), Qt.AlignCenter, spec["expression"] or "x   /   y"
    )
    p.drawText(747 + 4 * dx, 411, "x")
    p.drawText(743, 107, "y")
    path = QPainterPath()
    lift = True
    for pair in spec["points"]:
        if pair is None:
            lift = True
            continue
        point = QPointF(720 + 4 * dx * pair[0] / limit, 400 - 312 * pair[1] / limit)
        if lift:
            path.moveTo(point)
        else:
            path.lineTo(point)
        lift = False
    if spec["kind"] == "Vector" and not lift:
        a = math.atan2(point.y() - 400, point.x() - 720)
        for delta in (-0.45, 0.45):
            path.moveTo(point)
            path.lineTo(point - QPointF(math.cos(a + delta), math.sin(a + delta)) * 32)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(color, 7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(path)
    p.restore()


def open_plot(w):
    w.stop()
    old = w.obj if (w.obj or {}).get("plot") else None
    if old and old["locked"]:
        return w.statusBar().showMessage("Unlock the plot before editing.", 5000)
    current = (
        old["plot"]
        if old
        else {"kind": "Sine wave", "expression": PRESETS["Sine wave"], "limit": 2}
    )
    d = QDialog(w)
    d.setWindowTitle("Scientific Drawing")
    box = QVBoxLayout(d)
    pic = QLabel()
    box.addWidget(pic)
    form = QFormLayout()
    box.addLayout(form)
    kind = QComboBox()
    kind.addItems(list(PRESETS))
    kind.setCurrentText(current["kind"])
    expr = QLineEdit(current["expression"])
    expr.setMaxLength(160)
    limit = QDoubleSpinBox()
    limit.setRange(0.1, 1000)
    limit.setValue(current["limit"])
    form.addRow("Drawing", kind)
    form.addRow("f(x) or vector x, y", expr)
    form.addRow("Both axes ±", limit)
    status = QLabel()
    status.setWordWrap(True)
    box.addWidget(status)
    action = QPushButton("Update plot" if old else "Insert plot")
    action.setObjectName("primary")
    box.addWidget(action)
    color = QColor(old["color"] if old else "#007e77")

    def preview():
        try:
            spec = plot(kind.currentText(), expr.text().strip(), limit.value())
        except (TypeError, ValueError, SyntaxError, ArithmeticError) as exc:
            status.setText(str(exc))
            action.setEnabled(False)
            return
        action.setEnabled(True)
        status.setText(
            "Use radians and * for multiplication. Select a plot and reopen Scientific Drawing to edit."
        )
        pix = QPixmap(648, 360)
        with QPainter(pix) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            draw(painter, QRectF(pix.rect()), spec, color)
        pic.setPixmap(pix)
        return spec

    def preset(name):
        limit.setValue(5 if name in ("Vector", "Axes", "Function") else 2)
        expr.setEnabled(name != "Axes")
        expr.setText(PRESETS[name])
        preview()

    kind.currentTextChanged.connect(preset)
    expr.textChanged.connect(preview)
    limit.valueChanged.connect(preview)
    preview()
    action.clicked.connect(d.accept)
    if d.exec():
        spec = preview()
        if spec:
            w.before()
            obj = old or dict(
                layer("Plot"),
                x=240,
                y=140,
                w=1440,
                h=800,
                length=w.s["frames"],
                color=color.name(),
            )
            obj.update(plot=spec, text=kind.currentText())
            if not old:
                w.layers.append(obj)
                w.index = len(w.layers) - 1
            w.redraw()
            w.backup()
    d.deleteLater()
