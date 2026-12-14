from PySide6.QtGui import QColor, QPainter, QFont, QImage, QPen
from PySide6.QtCore import Qt, QRectF, QPointF
from collections import OrderedDict
from threading import RLock
import math
from .editing import evaluate, envelope
from PySide6.QtGui import QPainterPath


class ImageCache:
    """Limit retained pixels by bytes, including when export overlaps preview."""

    def __init__(self, limit=64 * 1024**2):
        self.limit = limit
        self.used = 0
        self.items = OrderedDict()
        self.lock = RLock()

    def __call__(self, path):
        with self.lock:
            if path in self.items:
                self.items.move_to_end(path)
                return self.items[path]
            im = QImage(str(path))
            size = im.sizeInBytes()
            if size and size <= self.limit:
                while self.used + size > self.limit or len(self.items) >= 128:
                    self.used -= self.items.popitem(last=False)[1].sizeInBytes()
                self.items[path] = im
                self.used += size
            return im

    def clear(self):
        with self.lock:
            self.used = 0
            self.items.clear()


image = ImageCache()


def transform(o, t):
    from PySide6.QtGui import QTransform

    p = QTransform()
    r = QRectF(o["x"], o["y"], o["w"], o["h"])
    p.translate(r.center().x(), r.center().y())
    motion = o.get("motion")
    elapsed = t - o["start"] + o["offset"]
    u = min(1, elapsed / 24)
    ease = 1 - (1 - u) ** 3
    if motion == "left":
        p.translate(-(o["x"] + o["w"]) * (1 - ease), 0)
    elif motion == "right":
        p.translate((1920 - o["x"]) * (1 - ease), 0)
    elif motion == "rise":
        p.translate(0, (1080 - o["y"]) * (1 - ease))
    elif motion == "pulse":
        scale = 1 + 0.09 * math.sin(elapsed * math.pi / 15)
        p.scale(scale, scale)
    elif motion == "zoom":
        p.scale(0.1 + 0.9 * ease, 0.1 + 0.9 * ease)
    elif motion == "spin":
        p.rotate(elapsed * 4)
    p.rotate(o["rotation"])
    p.translate(-r.center().x(), -r.center().y())
    return p


def paint(p, s, d, root, t, selected=-1, decoder=None):
    p.save()
    p.setClipRect(0, 0, 1920, 1080)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    p.fillRect(0, 0, 1920, 1080, QColor(s["bg"]))
    from .director import camera

    scale, pan_x, pan_y = camera(s, t)
    for i, o in enumerate(s["layers"]):
        if (
            o["hidden"]
            or not o["start"] <= t < o["start"] + o["length"]
            or o["kind"] == "Audio"
        ):
            continue
        o = evaluate(o, t)
        r = QRectF(o["x"], o["y"], o["w"], o["h"])
        p.save()
        if scale != 1 and not o.get("caption") and not o.get("presenter"):
            p.translate(pan_x, pan_y)
            p.scale(scale, scale)
        p.setOpacity(envelope(o, t - o["start"]) * o.get("opacity", 100) / 100)
        elapsed = t - o["start"] + o["offset"]
        if o.get("motion") == "fade":
            p.setOpacity(p.opacity() * min(1, elapsed / 24))
        p.setWorldTransform(transform(o, t), True)
        if o.get("wipe"):
            fraction = min(1, (t - o["start"] + 1) / o["wipe"])
            p.setClipRect(
                QRectF(r.x(), r.y(), r.width() * fraction, r.height()), Qt.IntersectClip
            )
        c = QColor(o["color"])
        p.setPen(c)
        if o["kind"] == "Ink":
            points = [QPointF(x, y) for frame, x, y in o["points"] if frame <= elapsed]
            if points:
                if o["tool"] == "Laser":
                    p.setBrush(c)
                    p.drawEllipse(points[-1], 16, 16)
                else:
                    if o["tool"] == "Highlighter":
                        p.setOpacity(0.42 * p.opacity())
                    p.setPen(
                        QPen(
                            c,
                            o.get("stroke", 46 if o["tool"] == "Highlighter" else 9),
                            Qt.SolidLine,
                            Qt.RoundCap,
                            Qt.RoundJoin,
                        )
                    )
                    pressure = o.get("pressure", [])
                    if pressure and len(pressure) >= len(points) and o["tool"] == "Pen":
                        pen = p.pen()
                        width = pen.widthF()
                        previous = points[0]
                        for i, point in enumerate(points):
                            pen.setWidthF(
                                width * (0.2 + 0.8 * max(0, min(1, pressure[i])))
                            )
                            p.setPen(pen)
                            if i:
                                p.drawLine(previous, point)
                            else:
                                p.drawPoint(point)
                            previous = point
                    elif len(points) == 1:
                        p.drawPoint(points[0])
                    else:
                        p.drawPolyline(points)
        elif o["kind"] == "Text":
            if o.get("caption"):
                p.fillRect(r.adjusted(-18, 0, 18, 0), QColor(8, 15, 30, 215))
            f = QFont(o.get("family", "DejaVu Sans"))
            f.setPixelSize(o["size"])
            f.setBold(o.get("bold", True))
            f.setItalic(o.get("italic", False))
            f.setUnderline(o.get("underline", False))
            align = {"Center": Qt.AlignHCenter, "Right": Qt.AlignRight}.get(
                o.get("align"), Qt.AlignLeft
            )
            p.setFont(f)
            if (o.get("runs") or o.get("spacing", 100) != 100) and not o.get("reveals"):
                from .typography import draw

                draw(p, o, r, f, align)
            elif o.get("reveals") and len(o["reveals"]) == len(o["text"].splitlines()):
                lines = o["text"].splitlines()
                sizes = [
                    p.boundingRect(r, Qt.TextWordWrap, line or " ").height()
                    * o.get("spacing", 100)
                    / 100
                    for line in lines
                ]
                y = r.center().y() - sum(sizes) / 2
                for line, h, at in zip(lines, sizes, o["reveals"]):
                    if elapsed >= at:
                        p.drawText(
                            QRectF(r.x(), y, r.width(), h),
                            align | Qt.TextWordWrap,
                            line,
                        )
                    y += h
            else:
                p.drawText(r, align | Qt.AlignVCenter | Qt.TextWordWrap, o["text"])
        elif o["asset"]:
            path = root / d["assets"][o["asset"]]["path"]
            im = (
                image(path)
                if o["kind"] == "Image"
                else decoder(path, t - o["start"] + o["offset"])
                if decoder
                else QImage()
            )
            if im.isNull() and getattr(decoder, "strict", False):
                raise ValueError(f"Cannot decode {path.name}")
            if im.isNull():
                p.drawText(r, Qt.AlignCenter, "Media unavailable")
            else:
                if o.get("circle"):
                    path = QPainterPath()
                    path.addEllipse(r)
                    p.setClipPath(path, Qt.IntersectClip)
                if o.get("mirror"):
                    p.translate(2 * r.center().x(), 0)
                    p.scale(-1, 1)
                src = QRectF(im.rect())
                if o.get("circle"):
                    side = min(src.width(), src.height())
                    src = QRectF(
                        (src.width() - side) / 2, (src.height() - side) / 2, side, side
                    )
                crop = o.get("crop", 0) / 100
                dx, dy = src.width() * crop, src.height() * crop
                p.drawImage(r, im, src.adjusted(dx, dy, -dx, -dy))
        elif o["kind"] in ("Rectangle", "Ellipse") and (
            o.get("no_fill") or o.get("outline_width")
        ):
            width = o.get("outline_width") or 6
            pen = QPen(QColor(o.get("outline_color", o["color"])), width)
            pen.setJoinStyle(Qt.MiterJoin)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush if o.get("no_fill") else c)
            if o["kind"] == "Ellipse":
                p.drawEllipse(r)
            else:
                p.drawRect(r)
        elif o["kind"] == "Ellipse":
            p.setBrush(c)
            p.drawEllipse(r)
        else:
            p.fillRect(r, c)
        p.restore()
        if i == selected:
            p.setPen(QPen(QColor("#436fe7"), 4, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(r)
    fade = s.get("dip", 0)
    if fade:
        p.setOpacity(max(0, 1 - min(t, s["frames"] - 1 - t) / fade))
        p.fillRect(0, 0, 1920, 1080, QColor("#000000"))
    p.restore()
