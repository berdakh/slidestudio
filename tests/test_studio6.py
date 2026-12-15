from pathlib import Path
import subprocess, shutil
from types import SimpleNamespace
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QLabel, QPushButton
import pytest
from slidestudio import capture, media, persistence as db
from slidestudio.studio import Studio


@pytest.fixture
def panel(qtbot, tmp_path):
    w = Studio()
    w.root = tmp_path
    w.saved = True
    w.confirm = lambda: True
    w.s["notes"] = "Read the script. " * 120
    db.prepare(tmp_path)
    qtbot.addWidget(w)
    sources = {
        k: {k: ["-re", "-f", "lavfi", "-i", src]}
        for k, src in [
            ("Screen", "testsrc2=s=320x180:r=30"),
            ("Camera", "testsrc=s=320x180:r=30"),
            ("Audio", "sine=frequency=440"),
            ("System", "sine=frequency=300"),
        ]
    }
    p = capture.Recorder(w, sources)
    qtbot.addWidget(p)
    p.delay.setValue(0)
    p.show()
    yield p
    if p.session:
        p.session.stop()


def test_four_tracks(panel, qtbot):
    p = panel
    for box in p.boxes.values():
        box.setCurrentIndex(1)
    qtbot.mouseClick(p.startButton, Qt.LeftButton)
    qtbot.waitUntil(lambda: p.state == "recording", timeout=2500)
    qtbot.waitUntil(
        lambda: p.level.value() > 0 and not p.camera.pixmap().isNull(), timeout=5000
    )
    qtbot.waitUntil(lambda: p.prompt.verticalScrollBar().value() > 0, timeout=5000)
    qtbot.mouseClick(p.pauseButton, Qt.LeftButton)
    qtbot.waitUntil(lambda: p.state == "paused", timeout=6000)
    qtbot.mouseClick(p.pauseButton, Qt.LeftButton)
    qtbot.waitUntil(lambda: p.state == "recording")
    qtbot.wait(1250)
    qtbot.mouseClick(p.stopButton, Qt.LeftButton)
    qtbot.waitUntil(lambda: p.result() == 1, timeout=5000)
    assert len(p.segments) == 2 and all(len(s) == 4 for s in p.segments)
    capture.insert_segments(p.w, p.segments, 12, "Top left")
    clips = p.w.layers[1:]
    assert len(clips) == 8 and clips[1]["x"] == 50 and clips[1]["y"] == 50
    assert len(set(o["group"] for o in clips)) == 2
    assert max(o["start"] + o["length"] for o in clips[:4]) == clips[4]["start"]
    assert p.w.save()
    assert db.read(p.w.root / "manifest.json") == p.w.data
    p.w.history(False)
    assert len(p.w.layers) == 1


def test_cancel_countdown(panel, qtbot):
    panel.start()
    assert panel.state == "idle"
    panel.boxes["Audio"].setCurrentIndex(1)
    panel.delay.setValue(3)
    panel.start()
    assert panel.state == "countdown"
    panel.reject()
    qtbot.waitUntil(lambda: not panel.isVisible())
    assert not list(panel.w.root.rglob("*.mkv"))


def test_detached_teleprompter(panel, qtbot, tmp_path):
    panel.w.workspace = QSettings(str(tmp_path / "prompter.ini"), QSettings.IniFormat)
    script = panel.w.s["notes"]
    panel.prompt.setPlainText("Temporary rehearsal cues.")
    qtbot.mouseClick(panel.prompt_button, Qt.LeftButton)
    window = panel.prompt_window
    assert window.isVisible() and window.isWindow()
    assert panel.prompt.window() is window and not panel.prompt_dock.isVisible()
    window.resize(460, 700)
    assert window.width() == 460 and window.height() == 700
    panel.prompt_size.setValue(34)
    panel.speed.setValue(0)
    assert "font-size:34px" in panel.prompt.styleSheet()
    assert panel.w.workspace.value("teleprompter/textSize", type=int) == 34
    assert panel.startButton.isEnabled() and panel.w.s["notes"] == script

    window.close()
    assert panel.prompt.window() is panel and panel.prompt.isVisible()
    assert panel.prompt.toPlainText() == "Temporary rehearsal cues."
    assert panel.speed.value() == 0 and panel.prompt_size.value() == 34
    panel.prompt_button.click()
    assert panel.prompt_window is window
    panel.reject()
    assert not window.isVisible()


def test_identify_displays(panel, qtbot):
    identify = next(
        b for b in panel.findChildren(QPushButton) if b.text() == "Identify displays"
    )
    qtbot.mouseClick(identify, Qt.LeftButton)
    labels = panel.display_labels
    screens = capture.x11.ordered_screens(panel.w)
    assert len(labels) == len(screens)
    for number, (overlay, screen) in enumerate(zip(labels, screens), 1):
        assert overlay.isVisible() and overlay.windowHandle().screen() == screen
        assert overlay.findChild(QLabel).text() == f"{number}\n{screen.name()}"
    qtbot.waitUntil(lambda: not labels, timeout=4000)


def test_storage(panel, monkeypatch):
    panel.boxes["Audio"].setCurrentIndex(1)
    monkeypatch.setattr(shutil, "disk_usage", lambda p: SimpleNamespace(free=500))
    panel.start()
    assert panel.session is None and "512" in panel.status.text()


def test_device_error(panel, qtbot):
    panel.options["Camera"]["Camera"] = ["-f", "v4l2", "-i", "/dev/no-such-video"]
    panel.boxes["Camera"].setCurrentIndex(1)
    panel.start()
    qtbot.waitUntil(lambda: not panel.isVisible(), timeout=5000)
    assert panel.error and not panel.segments and len(panel.w.layers) == 1


def test_ink_and_retake(panel, qtbot):
    from PySide6.QtCore import QPoint
    from slidestudio.export import export

    p = panel
    p.boxes["Audio"].setCurrentIndex(1)
    p.start()
    qtbot.waitUntil(lambda: p.state == "recording")
    for name in ["Pen", "Highlighter", "Laser"]:
        p.pad.tool = name
        qtbot.mousePress(p.pad, Qt.LeftButton, pos=p.pad.rect().center())
        qtbot.mouseMove(p.pad, p.pad.rect().center() + QPoint(42, 0))
        qtbot.mouseRelease(
            p.pad, Qt.LeftButton, pos=p.pad.rect().center() + QPoint(42, 0)
        )
    qtbot.wait(500)
    p.pad.clear()
    assert len(p.ink) == 3 and all("until" in o for o in p.ink)
    qtbot.wait(600)
    p.finish()
    qtbot.waitUntil(lambda: p.result() == 1, timeout=4000)
    capture.insert_segments(p.w, p.segments, 0, "Top right", p.inks)
    assert sum(o["kind"] == "Ink" for o in p.w.layers) == 3
    p.w.s["frames"] = 30
    out = p.w.root / "ink.mp4"
    export(p.w.data, p.w.root, out, 720)
    assert not media.Decoder()(out, 7).isNull()
    capture.insert_segments(p.w, p.segments, 0, "Top left", replace=True)
    assert [o["kind"] for o in p.w.layers] == ["Text", "Audio"]
    p.w.history(False)
    assert len(p.w.layers) == 5
