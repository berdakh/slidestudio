"""Small asynchronous tile cache. Only request tiles intersecting the viewport."""

from collections import OrderedDict
from PySide6.QtCore import QObject, Signal, Slot, QRunnable, QThreadPool, Qt, QRect
from PySide6.QtGui import QColor
from .platform_support import media_tool
from .media import Decoder
import subprocess
from PySide6.QtCore import QTimer

BLOCK = 900


def wave(path, start, coarse=False, *, detail=False):
    import numpy as np

    # Overview tiles cover ten minutes at one peak per four frames.
    size = 400 if coarse else 5 if detail else 100
    raw = subprocess.check_output(
        [
            media_tool("ffmpeg"),
            "-nostdin",
            "-v",
            "error",
            "-ss",
            str(start / 30),
            "-i",
            str(path),
            "-t",
            "600" if coarse else "3" if detail else "30",
            "-map",
            "0:a:0",
            "-ac",
            "1",
            "-ar",
            "3000" if coarse else "12000",
            "-f",
            "s16le",
            "-",
        ],
        stderr=subprocess.DEVNULL,
        timeout=15,
    )
    pcm = np.frombuffer(raw, dtype="<i2").astype("float32")
    return (
        np.minimum(
            255,
            np.abs(np.pad(pcm, (0, -len(pcm) % size))).reshape(-1, size).max(axis=1)
            / 128,
        )
        .astype("uint8")
        .tobytes()
    )


class Bus(QObject):
    ready = Signal(object, object)


class Tile(QRunnable):
    def __init__(self, bus, key):
        super().__init__()
        self.bus = bus
        self.key = key

    def run(self):
        kind, path, t = self.key
        result = None
        try:
            if kind in ("wave", "overview", "detail"):
                result = wave(path, t, kind == "overview", detail=kind == "detail")
            else:
                d = Decoder()
                try:
                    image = d(path, t)
                    if not image.isNull():
                        result = image.scaled(
                            96, 54, Qt.IgnoreAspectRatio, Qt.SmoothTransformation
                        )
                finally:
                    d.clear()
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        from shiboken6 import isValid

        if isValid(self.bus):
            self.bus.ready.emit(self.key, result)


class Tiles(QObject):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.bus = Bus()
        self.bus.ready.connect(self.receive, Qt.QueuedConnection)
        self.cache = OrderedDict()
        self.pending = set()
        self.refresh = QTimer(self)
        self.refresh.setSingleShot(True)
        self.refresh.timeout.connect(lambda: self.w.tracks.viewport().update())
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)

    def get(self, key):
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        if key not in self.pending and len(self.pending) < 16:
            self.pending.add(key)
            self.pool.start(Tile(self.bus, key))
        return None

    @Slot(object, object)
    def receive(self, key, result):
        self.pending.discard(key)
        self.cache[key] = result
        while len(self.cache) > 256:
            self.cache.popitem(last=False)
        if not self.refresh.isActive():
            self.refresh.start(16)

    def strip(self, p, o, path, a, b, k, left, right, y):
        # Quantize the spacing in source frames, preserving tile identity on scroll.
        step = max(1, round(77 / k))
        for frame in range(
            max(0, int((left - a) / (step * k))) * step,
            min(o["length"], int((right - a) / k) + 1),
            step,
        ):
            px = round(a + frame * k)
            im = self.get(("image", path, o["offset"] + frame))
            if im is not None:
                p.drawImage(
                    QRect(px, y + 4, max(1, round(a + (frame + step) * k) - px), 42), im
                )

    def peaks(self, p, o, path, a, b, k, left, right, y, compact=False):
        from .editing import envelope, allowed

        quiet = o["mute"] or not allowed(self.w.s, o)
        p.setPen(QColor("#8897a4" if quiet else ("#66e6b9" if compact else "#087768")))
        mid = y + (38 if compact else 25)
        manual = self.w.peaks.get(o["asset"])
        coarse = (right - left) / k > BLOCK * 12
        if coarse:
            kind, span, density = "overview", BLOCK * 20, 0.25
        elif k > 4 and self.w.lanes.zoom > 1:
            # Three seconds per tile at 80 peaks/frame for close edits.
            kind, span, density = "detail", 90, 80
        else:
            kind, span, density = "wave", BLOCK, 4
        tiles = {}
        for px in range(max(left, round(a)), min(right, round(b))):
            t = max(0, (px - a) / k)
            start = o["offset"] + t
            if manual and kind != "detail":
                peak = max(
                    manual[int(start) : int(start) + max(1, round(1 / k))], default=0
                )
            else:
                block = int(start // span) * span
                if block not in tiles:
                    tiles[block] = self.get((kind, path, block))
                data = tiles[block]
                if not data:
                    continue
                i = int((start - block) * density)
                peak = max(data[i : i + max(1, round(density / k))], default=0)
            power = peak / 255 * o["gain"] / 100 * envelope(o, t)
            h = round((7 if compact else 19) * min(1, power) ** 0.56)
            if power > 1:
                p.setPen(QColor("#c53e4c"))
            p.drawLine(px, mid - h, px, mid + h)
            if power > 1:
                p.setPen(
                    QColor(
                        "#8897a4" if quiet else ("#66e6b9" if compact else "#087768")
                    )
                )
