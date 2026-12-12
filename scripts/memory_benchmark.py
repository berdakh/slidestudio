"""Measure retained slide memory in an isolated process, with a reproducible 4K deck."""

import resource
import tempfile
import time
from pathlib import Path
from slidestudio.offline import offline

offline()
from PySide6.QtGui import QImage, QColor, QPainter
from slidestudio.studio import Studio, QApplication
from slidestudio import persistence as db
from slidestudio.domain import slide, project, layer

start = time.monotonic()
app = QApplication([])
w = Studio()
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    data = dict(project(), slides=[])
    db.prepare(root)
    for i in range(24):
        im = QImage(3840, 2160, QImage.Format_RGB32)
        im.fill(QColor.fromHsv(15 * i, 175, 188))
        with QPainter(im) as p:
            p.drawText(180, 300, f"Slide {i + 1}")
        key = str(i)
        path = f"assets/{key}.bmp"
        assert im.save(str(root / path))
        data["assets"][key] = dict(path=path, name=key)
        data["slides"].append(
            dict(
                slide(),
                layers=[dict(layer("Image"), asset=key, x=0, y=0, w=1920, h=1080)],
            )
        )
        del im
    w.reset(data, root, True)
    w.show()
    app.processEvents()
    for i in range(24):
        w.nav.setCurrentRow(i)
        app.processEvents()
        snap = w.canvas.grab().toImage()
        assert (
            snap.pixelColor(snap.width() // 2, snap.height() // 2).rgb()
            == QColor.fromHsv(i * 15, 175, 188).rgb()
        )
    print(
        "24 4K slides rendered",
        round(time.monotonic() - start, 2),
        "seconds",
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "peak KiB",
    )
