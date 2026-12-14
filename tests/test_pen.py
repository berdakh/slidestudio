import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QInputDevice, QPointingDevice, QTabletEvent
from PySide6.QtWidgets import QApplication

from slidestudio import capture, media
from slidestudio import persistence as db
from slidestudio.export import export
from slidestudio.studio import Studio


@pytest.fixture
def editor(qtbot, tmp_path):
    w = Studio()
    w.root = tmp_path
    w.saved = True
    w.confirm = lambda: True
    db.prepare(tmp_path)
    qtbot.addWidget(w)
    w.show()
    qtbot.wait(80)
    return w


def stroke(view, erase=False):
    device = QPointingDevice(
        "Yoga",
        123,
        QInputDevice.DeviceType.Stylus,
        QPointingDevice.PointerType.Eraser
        if erase
        else QPointingDevice.PointerType.Pen,
        QInputDevice.Capability.Position | QInputDevice.Capability.Pressure,
        1,
        2,
    )
    for kind, x, p in [
        (QEvent.TabletPress, 300, 0.1),
        (QEvent.TabletMove, 600, 0.2),
        (QEvent.TabletMove, 900, 1),
        (QEvent.TabletRelease, 900, 0),
    ]:
        pos = view.origin + QPointF(x, 200) * view.scale
        ev = QTabletEvent(
            kind,
            device,
            pos,
            pos,
            p,
            0,
            0,
            0,
            0,
            0,
            Qt.NoModifier,
            Qt.NoButton if kind == QEvent.TabletMove else Qt.LeftButton,
            Qt.NoButton if kind == QEvent.TabletRelease else Qt.LeftButton,
        )
        QApplication.sendEvent(view, ev)
        assert ev.isAccepted()


def test_pressure_export_erase_undo(editor, qtbot):
    w = editor
    w.s["frames"] = 12
    w.drawing.actions["Pen"].trigger()
    w.drawing.widths["Pen"] = 36
    stroke(w.canvas)
    o = w.layers[-1]
    assert o["pressure"] == [0.1, 0.2, 1]
    assert len(w.layers) == 2 and o["length"] == 12
    assert w.save()
    assert db.read(w.root / "manifest.json") == w.data
    out = w.root / "pen.mp4"
    export(w.data, w.root, out, 720)
    im = media.Decoder()(out, 4)
    assert not im.isNull()

    def thickness(x):
        return sum(im.pixelColor(x, y).green() < 170 for y in range(100, 170))

    assert thickness(500) > thickness(300) > 0
    stroke(w.canvas, True)
    assert len(w.layers) == 1
    w.history(False)
    assert w.layers[-1] == o
    qtbot.keyClick(w.canvas, Qt.Key_Escape)
    assert w.drawing.tool == "Select"


def test_mouse_and_lock(editor, qtbot):
    w = editor
    w.drawing.choose("Highlighter")
    qtbot.mouseClick(w.canvas, Qt.LeftButton, pos=w.canvas.rect().center())
    assert "pressure" not in w.layers[-1] and w.layers[-1]["tool"] == "Highlighter"
    w.layers[-1]["locked"] = True
    w.drawing.clear()
    assert len(w.layers) == 2
    w.layers[-1]["locked"] = False
    qtbot.mouseClick(w.canvas, Qt.RightButton, pos=w.canvas.rect().center())
    assert len(w.layers) == 1


def test_timed_stylus(editor, qtbot):
    options = {
        "Screen": {},
        "Camera": {},
        "System": {},
        "Audio": {"Test": ["-re", "-f", "lavfi", "-i", "sine=frequency=400"]},
    }
    p = capture.Recorder(editor, options, True)
    qtbot.addWidget(p)
    p.delay.setValue(0)
    p.show()
    p.start()
    try:
        qtbot.waitUntil(lambda: p.state == "recording")
        qtbot.wait(230)
        stroke(p.pad)
        qtbot.wait(240)
        stroke(p.pad, True)
        assert p.ink[0]["until"] > p.ink[0]["start"]
        qtbot.wait(600)
        p.finish()
        qtbot.waitUntil(lambda: p.result() == 1, timeout=5000)
        capture.insert_segments(editor, p.segments, 0, "Top right", p.inks)
        ink = next(o for o in editor.layers if o["kind"] == "Ink")
        assert ink["pressure"] == [0.1, 0.2, 1]
        assert ink["length"] == p.inks[0][0]["until"] - p.inks[0][0]["start"]
    finally:
        if p.session:
            p.session.stop()
