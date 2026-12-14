"""Project-local media previews. A drop references an existing asset by ID."""

from PySide6.QtCore import QMimeData, QSize, Qt
from PySide6.QtGui import QColor, QDrag, QIcon, QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import QListWidget

from . import domain, media


class MediaBin(QListWidget):
    def __init__(self, w):
        super().__init__()
        self.w = w
        self.setDragEnabled(True)
        self.setToolTip("Drag to the canvas or double-click to insert")
        self.setIconSize(QSize(96, 54))
        w.lanes.tiles.bus.ready.connect(self.ready, Qt.QueuedConnection)

    def startDrag(self, actions):
        item = self.currentItem()
        if not item or item.isHidden():
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData("application/x-studio-asset", item.data(Qt.UserRole).encode())
        drag.setMimeData(mime)
        drag.setPixmap(item.icon().pixmap(96, 54))
        drag.exec(Qt.CopyAction)

    def ready(self, key, result):
        if self.isVisible():
            self.previews()

    def previews(self):
        for i in range(self.count()):
            item = self.item(i)
            if item.data(Qt.UserRole + 1) or item.isHidden():
                continue
            a = self.w.data["assets"].get(item.data(Qt.UserRole))
            if not a:
                continue
            path = self.w.root / a["path"]
            if "frames" not in a:
                reader = QImageReader(str(path))
                reader.setScaledSize(reader.size().scaled(96, 54, Qt.KeepAspectRatio))
                pic = reader.read()
                if not pic.isNull():
                    item.setIcon(QIcon(QPixmap.fromImage(pic)))
                item.setData(Qt.UserRole + 1, True)
                continue
            video = a.get("width")
            key = (
                ("image", path, min(15, a["frames"] // 2))
                if video
                else ("wave", path, 0)
            )
            tiles = self.w.lanes.tiles
            result = tiles.get(key)
            if result is None:
                if key in tiles.cache:
                    item.setData(Qt.UserRole + 1, True)
                continue
            if video:
                pix = QPixmap.fromImage(result)
            else:
                pix = QPixmap(96, 54)
                pix.fill(QColor("#123832"))
                with QPainter(pix) as p:
                    p.setPen(QColor("#6be4bd"))
                    for x in range(96):
                        h = 1 + round(
                            23
                            * (
                                max(
                                    result[
                                        x * len(result) // 96 : (x + 1)
                                        * len(result)
                                        // 96
                                    ],
                                    default=0,
                                )
                                / 255
                            )
                            ** 0.6
                        )
                        p.drawLine(x, 27 - h, x, 27 + h)
            item.setIcon(QIcon(pix))
            item.setData(Qt.UserRole + 1, True)


def place(w, key, point=None):
    a = w.data["assets"].get(key)
    if not a:
        return
    w.stop()
    if "frames" in a:
        o = media.clip(a, key, a["name"], 0)
    else:
        size = QImageReader(str(w.root / a["path"])).size()
        if not size.isValid() or size.isEmpty():
            return w.error("Media unavailable")
        size.scale(1320, 800, Qt.KeepAspectRatio)
        o = dict(
            domain.layer("Image", a["name"]),
            asset=key,
            w=size.width(),
            h=size.height(),
            length=w.s["frames"],
        )
    if o["kind"] != "Audio":
        for field, extent, total, center in (
            ("x", "w", 1920, point.x() if point is not None else 960),
            ("y", "h", 1080, point.y() if point is not None else 540),
        ):
            o[field] = max(0, min(total - o[extent], round(center - o[extent] / 2)))
    w.before()
    w.layers.append(o)
    w.s["frames"] = max(w.s["frames"], o["length"])
    w.refresh()
