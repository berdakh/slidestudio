"""Canvas decorations and transactional edits in slide coordinates."""

import math
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QPen
from .render import transform
from .editing import evaluate, add_key


def lens(w, o):
    from .director import camera
    from PySide6.QtGui import QTransform

    result = QTransform()
    if o and not o.get("caption") and not o.get("presenter"):
        scale, x, y = camera(w.s, w.t)
        result.translate(x, y)
        result.scale(scale, scale)
    return result


def active(o, t):
    return (
        o["kind"] not in ("Audio", "Ink")
        and not o["hidden"]
        and o["start"] <= t < o["start"] + o["length"]
    )


def rect(o):
    return QRectF(o["x"], o["y"], o["w"], o["h"])


def corners(o, t, scale):
    r = rect(o)
    tr = transform(o, t)
    pts = [
        tr.map(v) for v in (r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft())
    ]
    mid = (pts[0] + pts[1]) / 2
    v = mid - r.center()
    pts.append(mid + v * (24 / scale / max(0.01, math.hypot(v.x(), v.y()))))
    return pts


def axes(r):
    return (
        (r.left(), r.center().x(), r.right()),
        (r.top(), r.center().y(), r.bottom()),
    )


def angle(pt):
    return math.degrees(math.atan2(pt.y(), pt.x()))


class Handles:
    def __init__(self, w):
        self.w = w
        self.ids = set()
        self.drag = None
        self.guides = []

    def select(self):
        w = self.w
        self.ids = {w.obj["id"]} if w.obj else set()
        self.drag = None
        self.guides = []

    def objects(self):
        return [o for o in self.w.layers if o["id"] in self.ids and active(o, self.w.t)]

    def draw(self, p):
        w = self.w
        if getattr(w, "tick", None) and w.tick.isActive():
            return
        z = w.canvas.scale
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing)
        for o in self.objects():
            v = evaluate(o, w.t)
            pts = [lens(w, o).map(pt) for pt in corners(v, w.t, z)]
            p.setPen(QPen(QColor("#91a1bb" if o["locked"] else "#448fff"), 1.6 / z))
            for i in range(4):
                p.drawLine(pts[i], pts[(i + 1) % 4])
            if o["locked"] or o is not w.obj:
                continue
            p.drawLine((pts[0] + pts[1]) / 2, pts[-1])
            p.setBrush(QColor("white"))
            for pt in pts[:-1]:
                p.drawRect(QRectF(pt.x() - 4 / z, pt.y() - 4 / z, 8 / z, 8 / z))
            p.setBrush(QColor("#2864ee"))
            p.drawEllipse(pts[-1], 5 / z, 5 / z)
        p.setPen(QPen(QColor("#f544a5"), 1.5 / z, Qt.DashLine))
        p.setWorldTransform(lens(w, w.obj), True)
        for axis, x in self.guides:
            if axis:
                p.drawLine(0, round(x), 1920, round(x))
            else:
                p.drawLine(round(x), 0, round(x), 1080)
        p.restore()

    def handle(self, pos):
        w = self.w
        if w.obj and not w.obj["locked"] and active(w.obj, w.t):
            for i, q in enumerate(corners(evaluate(w.obj, w.t), w.t, w.canvas.scale)):
                if (
                    pos - lens(w, w.obj).map(q)
                ).manhattanLength() * w.canvas.scale < 11:
                    return i
        return -1

    def press(self, e):
        if e.button() == Qt.MiddleButton:
            self.w.canvas.drag_pan = e.position()
            return
        if e.button() != Qt.LeftButton:
            return
        w = self.w
        w.stop()
        pos = w.point(e)
        mode = self.handle(pos)
        if mode < 0:
            multi = e.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier)
            for i in reversed(range(len(w.layers))):
                o = w.layers[i]
                if not active(o, w.t):
                    continue
                v = evaluate(o, w.t)
                if not rect(v).contains(
                    transform(v, w.t)
                    .inverted()[0]
                    .map(lens(w, o).inverted()[0].map(pos))
                ):
                    continue
                ids = self.ids.copy() if multi or o["id"] in self.ids else set()
                if multi and o["id"] in ids:
                    ids.remove(o["id"])
                    w.tracks.setCurrentRow(
                        next((j for j, q in enumerate(w.layers) if q["id"] in ids), -1)
                    )
                    self.ids = ids
                    w.canvas.update()
                    return
                from .workspace import inspect_selection

                inspect_selection(w)
                ids.add(o["id"])
                w.tracks.setCurrentRow(i)
                self.ids = ids
                w.canvas.update()
                if o["locked"]:
                    return
                break
            else:
                w.tracks.setCurrentRow(-1)
                self.select()
                w.canvas.update()
                return
        if not w.obj:
            return
        selected = self.objects() if mode < 0 else [w.obj]
        self.drag = (
            pos,
            mode,
            [(o, evaluate(o, w.t).copy()) for o in selected if not o["locked"]],
        )
        self.changed = False

    def snap(self, values, delta):
        w = self.w

        def bounds(v):
            return transform(v, w.t).mapRect(rect(v))

        box = QRectF()
        for _, v in values:
            box = box.united(bounds(v))
        box.translate(delta)
        targets = [axes(QRectF(0, 0, 1920, 1080))] + [
            axes(bounds(evaluate(o, w.t)))
            for o in w.layers
            if o["id"] not in self.ids and active(o, w.t)
        ]
        for axis, edges in enumerate(axes(box)):
            # Equal spacing between the nearest objects on opposite sides.
            close = [
                t
                for t in targets[1:]
                if t[1 - axis][0] < axes(box)[1 - axis][2]
                and t[1 - axis][2] > axes(box)[1 - axis][0]
            ]
            left = max(
                (t[axis][2] for t in close if t[axis][2] <= edges[0]), default=None
            )
            right = min(
                (t[axis][0] for t in close if t[axis][0] >= edges[2]), default=None
            )
            _, diff, x = min(
                (abs(dst - src), dst - src, dst)
                for dsts in targets
                for dst in dsts[axis]
                for src in edges
            )
            if left is not None and right is not None:
                equal = (left + right) / 2 - edges[1]
                if abs(equal) <= abs(diff) and abs(equal) * w.canvas.scale <= 6:
                    self.guides.extend([(axis, left), (axis, right)])
                    diff, x = equal, (left + right) / 2
            if abs(diff) * w.canvas.scale <= 6:
                self.guides.append((axis, x))
                delta += QPointF(0, diff) if axis else QPointF(diff, 0)
        return delta

    def move(self, e):
        c = self.w.canvas
        if c.drag_pan is not None and e.buttons() & Qt.MiddleButton:
            c.pan += e.position() - c.drag_pan
            c.drag_pan = e.position()
            c.sync_view()
            c.update()
            return
        w = self.w
        pos = w.point(e)
        if not self.drag:
            i = self.handle(pos)
            w.canvas.setCursor(
                Qt.ArrowCursor
                if i < 0
                else Qt.OpenHandCursor
                if i == 4
                else Qt.SizeBDiagCursor
                if i % 2
                else Qt.SizeFDiagCursor
            )
            return
        start, mode, values = self.drag
        inv_lens = lens(w, w.obj).inverted()[0]
        pos, start = inv_lens.map(pos), inv_lens.map(start)
        delta = pos - start
        if not self.changed:
            if delta.manhattanLength() * w.canvas.scale < 2:
                return
            w.before()
            self.changed = True
        self.guides = []
        if mode < 0 and not e.modifiers() & Qt.AltModifier:
            delta = self.snap(values, delta)
        for o, v in values:
            r = rect(v)
            c = r.center()
            if mode < 0:
                updates = dict(x=round(v["x"] + delta.x()), y=round(v["y"] + delta.y()))
            elif mode == 4:
                rot = v["rotation"] + angle(pos - c) - angle(start - c)
                if e.modifiers() & Qt.ShiftModifier:
                    rot = round(rot / 15) * 15
                updates = dict(rotation=round((rot + 180) % 360 - 180))
            else:
                tr = transform(v, w.t)
                inv = tr.inverted()[0]
                d = inv.map(pos) - inv.map(start)
                sx = -1 if mode in (0, 3) else 1
                sy = -1 if mode < 2 else 1
                width = max(8, round(r.width() + sx * d.x()))
                height = max(8, round(r.height() + sy * d.y()))
                if e.modifiers() & Qt.ShiftModifier:
                    height = max(8, round(width * r.height() / max(1, r.width())))
                shift = QPointF(
                    sx * (width - r.width()) / 2, sy * (height - r.height()) / 2
                )
                center = c + tr.map(shift) - tr.map(QPointF())
                updates = dict(
                    x=round(center.x() - width / 2),
                    y=round(center.y() - height / 2),
                    w=width,
                    h=height,
                )
            if o.get("keys"):
                temp = dict(v, **updates)
                add_key(temp, w.t)
                o["keys"] = temp["keys"]
            else:
                o.update(updates)
        w.canvas.update()
        w.tracks.viewport().update()

    def release(self, e):
        self.w.canvas.drag_pan = None
        if not self.drag:
            return
        self.drag = None
        self.guides = []
        if self.changed:
            ids = self.ids.copy()
            self.w.redraw()
            self.ids = ids
        self.w.canvas.update()
