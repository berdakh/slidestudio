"""Desktop performance controls and a reproducible display test."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtCore import QSettings, QTimer, QEventLoop
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QPushButton
from . import acceleration as accel, authoring, media
from .render import image
from .assistant_ui import run


def settings():
    return QSettings("SlideStudio", "Professional")


def initialize(w):
    pref = settings()
    mode = pref.value("encoder", "auto")
    w.encoder = mode if mode in accel.NAMES else "auto"
    w.ai_device = "cpu" if pref.value("ai") == "cpu" else "auto"
    limit = str(pref.value("cache", "64"))
    image.limit = int(limit if limit in ("32", "64", "128", "256") else 64) * 1024**2


def report(height=720):
    from importlib.util import find_spec

    lines = [f"H.264 test • {height}p"]
    for key, node, error in accel.probes(height):
        lines.append(
            f"{accel.NAMES[key]} {node} • "
            + (error.splitlines()[0] if error else "passed")
        )
    if find_spec("onnxruntime"):
        import onnxruntime as ort

        ort.disable_telemetry_events()
        lines.append("ONNX providers • " + ", ".join(ort.get_available_providers()))
    if find_spec("ctranslate2"):
        import ctranslate2

        try:
            lines.append(
                f"Whisper CUDA devices • {ctranslate2.get_cuda_device_count()}"
            )
        except (RuntimeError, OSError):
            lines.append("Whisper CUDA unavailable")
    return "\n".join(lines)


def configure(w):
    d, f = authoring.form(w, "Performance • SlideStudio")
    d.resize(650, 460)
    encoder = authoring.choice(list(accel.NAMES.values()))
    encoder.setCurrentText(accel.NAMES[w.encoder])
    ai = authoring.choice(["Automatic • CUDA when available", "CPU only"])
    ai.setCurrentIndex(int(w.ai_device == "cpu"))
    budget = authoring.choice(["32", "64", "128", "256"])
    budget.setCurrentText(str(image.limit // 1024**2))
    f.addRow("MP4 encoder", encoder)
    f.addRow("Speech and semantic models", ai)
    f.addRow("Image cache in MiB", budget)
    f.addRow(
        QLabel("Automatic retries on CPU after an encoder failure. Qwen uses CPU.")
    )
    output = QPlainTextEdit()
    output.setReadOnly(True)
    output.setPlaceholderText("Test encoders before forcing a specific device.")
    f.addRow(output)
    row = authoring.choice(["720", "1080", "2160"])
    f.addRow("Probe height", row)
    button = QPushButton("Test encoders and inspect AI providers")

    def scan():
        accel.probes.cache_clear()
        run(
            w,
            dict(mode="performance", height=int(row.currentText())),
            lambda result, _: output.setPlainText(result),
        )

    button.clicked.connect(scan)
    f.addRow(button)
    f.addRow(authoring.buttons(d, "Apply"))
    if d.exec():
        pref = settings()
        pref.setValue("encoder", list(accel.NAMES)[encoder.currentIndex()])
        pref.setValue("ai", "cpu" if ai.currentIndex() else "auto")
        pref.setValue("cache", budget.currentText())
        pref.sync()
        image.clear()
        initialize(w)
    d.deleteLater()


def desktop_check(app, w, require_native=True):
    """Exercise an exposed application window without capturing any other windows."""
    from .production_ui import background
    from .domain import project, slide
    from . import persistence as db
    from PySide6.QtTest import QTest
    from PySide6.QtCore import Qt

    platform = app.platformName()
    native = platform.startswith("wayland") or platform == "xcb"
    if require_native and not native:
        raise RuntimeError(f"Native X11 or Wayland required. Qt uses {platform}.")
    if not QTest.qWaitForWindowExposed(w, 5000):
        raise RuntimeError("Window was not exposed")
    w.error = lambda message: print(str(message), flush=True)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        db.prepare(root)
        data = project()
        data["slides"].append(dict(slide(), bg="#1271b8", frames=30))
        data["slides"][0].update(frames=30, bg="#db4822")
        data["slides"][0]["layers"][0].update(length=30, text="Display check")
        db.write(root / "manifest.json", data)
        w.reset(db.read(root / "manifest.json"), root, True)
        for i in range(w.ribbon.count()):
            QTest.mouseClick(w.ribbon, Qt.LeftButton, pos=w.ribbon.tabRect(i).center())
            if w.tools.currentIndex() != i:
                raise RuntimeError("Ribbon navigation failure")
        w.nav.setCurrentRow(1)
        w.toggle()
        loop = QEventLoop()
        QTimer.singleShot(260, loop.quit)
        loop.exec()
        w.stop()
        if w.i != 1 or w.t < 1 or w.canvas.grab().isNull():
            raise RuntimeError("Preview failed")
        path = root / "check.mp4"
        background(w, w.data, path, 720)
        used = []
        w.job.status.connect(used.append)
        w.job.finished.connect(loop.quit)
        loop.exec()
        if not path.is_file() or media.probe(path)["frames"] != 60:
            raise RuntimeError("Render failed")
        decoder = media.Decoder()
        for index, frame in enumerate([10, 40]):
            im = decoder(path, frame)
            if im.isNull() or im.pixelColor(30, 30).getRgb()[index * 2] < 150:
                raise RuntimeError("Decoded slide mismatch")
        decoder.clear()
        print(
            json.dumps(
                dict(
                    platform=platform,
                    native_backend=native,
                    screen=app.primaryScreen().size().toTuple(),
                    window_exposed=True,
                    tabs=w.ribbon.count(),
                    playback=True,
                    encode=used,
                    decoded_frames_checked=[10, 40],
                    capture_tested=False,
                )
            ),
            flush=True,
        )
    w.close()
