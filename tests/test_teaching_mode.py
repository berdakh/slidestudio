import math
import os

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QInputDialog

from slidestudio import capture, domain, media, persistence, smart_ink, teaching_mode
from slidestudio.equation_preview import Preview
from slidestudio.export import export
from slidestudio.ink import annotation
from slidestudio.ink_math import InkMath
from slidestudio.studio import Studio


@pytest.fixture
def w(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    editor = Studio()
    editor.confirm = lambda: True
    editor.root = tmp_path
    editor.saved = True
    persistence.prepare(tmp_path)
    qtbot.addWidget(editor)
    editor.show()
    qtbot.waitExposed(editor)
    return editor


@pytest.mark.parametrize(
    "name,points",
    [
        ("Line", [(0, 0), (50, 2), (100, 4)]),
        (
            "Circle",
            [
                (
                    100 + 60 * math.cos(i * math.pi / 16),
                    100 + 60 * math.sin(i * math.pi / 16),
                )
                for i in range(33)
            ],
        ),
        ("Rectangle", [(0, 1), (100, 2), (102, 70), (2, 72), (0, 0)]),
        ("Arrow", [(0, 0), (150, 1), (120, -22), (150, 0), (120, 18)]),
    ],
)
def test_geometry(name, points):
    o = annotation("Pen", 0, 0, 0)
    o["points"] = [[i, x, y] for i, (x, y) in enumerate(points)]
    smart_ink.straighten(o)
    assert o["text"] == name
    assert o["points"][-1][0] == len(points) - 1
    assert all(type(v) == int for row in o["points"] for v in row)


def test_replay_and_undo(w, qtbot, monkeypatch):
    w.drawing.smart.setChecked(True)
    w.drawing.choose("Pen")
    center = w.canvas.rect().center()
    qtbot.mousePress(w.canvas, Qt.LeftButton, pos=center)
    qtbot.mouseMove(w.canvas, center + QPoint(92, 3))
    qtbot.mouseRelease(w.canvas, Qt.LeftButton, pos=center + QPoint(92, 3))
    ink = w.layers[-1]
    assert ink["text"] == "Line" and ink["points"][0][2] == ink["points"][-1][2]
    w.layers.append(dict(annotation("Pen", 0, 300, 200), locked=True))
    w.seek(12)
    monkeypatch.setattr(QInputDialog, "getDouble", lambda *a: (1, True))
    w.commands["Ink Replay"].trigger()
    w.stop()
    assert ink["start"] == 12 and ink["points"][-1][0] == 29
    assert not w.layers[-1].get("replay")
    w.history(False)
    assert not w.layers[-2].get("replay")


@pytest.mark.parametrize("engine", [0, 1])
def test_async_preview(w, qtbot, engine):
    if engine == 0 and not os.getenv("TEST_LATEX"):
        pytest.skip("Optional TeX Live")
    d = InkMath(w)
    qtbot.addWidget(d)
    d.show()
    preview = d.findChild(Preview)
    d.engine.setCurrentIndex(engine)
    d.code.setPlainText("E=")
    d.code.setPlainText(r"E=\frac{h}{T}")
    qtbot.waitUntil(lambda: not preview.pixmap().isNull(), timeout=15000)
    d.code.setPlainText("x^2")
    d.reject()
    assert not preview.pending.isActive() and preview.work is None


def test_teaching_record_and_spotlight(w, qtbot, tmp_path):
    w.layers.clear()
    w.s["frames"] = 30
    w.slides.append(domain.slide())
    w.refresh()
    panel = teaching_mode.Teaching(
        w,
        {
            "Audio": {"tone": ["-re", "-f", "lavfi", "-i", "sine=frequency=400"]},
            "Camera": {},
            "Screen": {},
            "System": {},
        },
    )
    qtbot.addWidget(panel)
    panel.show()
    qtbot.waitExposed(panel)
    assert panel.isFullScreen()
    pad = panel.pad
    pad.tool = "Spotlight"
    middle = pad.rect().center()
    qtbot.mousePress(pad, Qt.LeftButton, pos=middle)
    image = pad.grab().toImage()
    assert image.pixelColor(middle).red() > 235
    assert image.pixelColor(middle + QPoint(round(pad.scale * 400), 0)).red() < 130
    qtbot.mouseRelease(pad, Qt.LeftButton, pos=middle)
    assert not w.layers
    panel.startButton.click()
    try:
        qtbot.waitUntil(lambda: panel.state == "recording", timeout=5000)
        qtbot.wait(250)
        middle = pad.rect().center()
        qtbot.mousePress(pad, Qt.LeftButton, pos=middle)
        qtbot.wait(450)
        qtbot.mouseRelease(pad, Qt.LeftButton, pos=middle)
        qtbot.wait(550)
        panel.next.click()
        qtbot.waitUntil(lambda: w.i == 1 and panel.state == "idle", timeout=5000)
        assert panel.isVisible() and panel.startButton.isEnabled()
        assert not panel.segments and not panel.inks and not w.layers
        first_slide = w.slides[0]
        spot = next(o for o in first_slide["layers"] if o["kind"] == "Ink")
        assert spot["tool"] == "Spotlight"
        assert any(o["kind"] == "Audio" for o in first_slide["layers"])
        panel.prev.click()
        assert w.i == 0 and sum(o["kind"] == "Audio" for o in w.layers) == 1
        w.slides.pop()
        out = tmp_path / "focus.mp4"
        export(w.data, w.root, out, 720)
        decode = media.Decoder()
        frame = decode(out, spot["start"] + 2)
        assert frame.pixelColor(640, 360).red() > 230
        assert frame.pixelColor(240, 360).red() < 140
        assert (
            decode(out, spot["start"] + spot["length"]).pixelColor(240, 360).red() > 230
        )
    finally:
        if panel.session:
            panel.session.stop()


def test_navigation_keeps_same_fullscreen_window(w, qtbot, monkeypatch):
    w.s.update(bg="#244c70", dip=12)
    w.slides.append(dict(domain.slide(), bg="#358360", dip=12))
    w.refresh()
    opts = {
        "Audio": {"A": ["input"], "B": ["input"]},
        "System": {},
        "Camera": {},
        "Screen": {},
    }
    panel = teaching_mode.Teaching(w, opts)
    qtbot.addWidget(panel)
    panel.show()
    qtbot.waitExposed(panel)
    window_id = panel.winId()
    hidden = []
    original_hide = panel.hideEvent

    def watch_hide(event):
        hidden.append(True)
        original_hide(event)

    monkeypatch.setattr(panel, "hideEvent", watch_hide)

    def center_color():
        image = panel.pad.grab().toImage()
        return image.pixelColor(image.width() // 2, image.height() // 2).name()

    panel.pad.drawing.smart.setChecked(True)
    panel.pad.drawing.choose("Highlighter")
    panel.boxes["Audio"].setCurrentIndex(2)
    assert center_color() == "#244c70"
    panel.next.click()
    assert w.i == 1 and center_color() == "#358360"
    assert panel.isFullScreen() and panel.winId() == window_id and not hidden
    assert panel.position.text() == "Slide 2 / 2"
    assert panel.pad.tool == "Highlighter" and panel.pad.drawing.smart.isChecked()
    assert panel.boxes["Audio"].currentIndex() == 2 and panel.state == "idle"
    panel.prev.click()
    assert w.i == 0 and center_color() == "#244c70" and not hidden
    assert [slide["dip"] for slide in w.slides] == [12, 12]
