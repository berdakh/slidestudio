"""No physical inputs, speakers or desktop required."""

import os
import struct

import pytest
from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QApplication, QPushButton

from slidestudio import capture, device_check as dc, persistence
from slidestudio.studio import Studio


def virtual(source):
    return ["-f", "lavfi", "-i", source]


@pytest.fixture
def inputs():
    return {
        "Screen": {},
        "Camera": {"Webcam": ["-re", *virtual("testsrc2=size=640x360:rate=10")]},
        "Audio": {
            "Microphone": virtual("sine=frequency=400"),
            "Silent": virtual("anullsrc"),
        },
        "System": {},
    }


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setattr(dc, "outputs", lambda: ["Speakers", "Headphones"])
    monkeypatch.setattr(dc, "pulse", lambda *a: "Microphone")
    return QSettings(str(tmp_path / "config.ini"), QSettings.IniFormat)


@pytest.mark.parametrize(
    "caps,device,valid",
    [
        (1, 0, True),
        (0x80000001, 0x00800000, False),
        (0x80000001, 1, True),
        (0, 0, False),
    ],
)
def test_v4l2_caps(monkeypatch, tmp_path, caps, device, valid):
    path = tmp_path / "video1"
    path.touch()

    def ioctl(fd, request, buf, mutate):
        assert request == 0x80685600
        buf[16:19] = b"Cam"
        struct.pack_into("=II", buf, 84, caps, device)

    monkeypatch.setattr(dc.fcntl, "ioctl", ioctl)
    assert dc.camera_name(path) == ("Cam" if valid else None)


def test_voice_discovery_never_opens_camera(monkeypatch):
    monkeypatch.setattr(dc, "camera_name", lambda path: pytest.fail("camera queried"))
    monkeypatch.setattr(
        dc, "pulse", lambda *args: "0 mic pulse\n1 speaker.monitor pulse"
    )
    choices = capture.devices("", voice_only=True)
    assert list(choices["Audio"]) == ["mic"]
    assert not any(choices[k] for k in ("Screen", "System", "Camera"))


def test_mic_replay_speaker_and_silence(qtbot, settings, inputs, tmp_path, monkeypatch):
    player = tmp_path / "paplay"
    player.write_text("""#!/usr/bin/env python3
import pathlib,sys
assert '--device=Headphones' in sys.argv
pathlib.Path(__file__).with_suffix('.bin').write_bytes(sys.stdin.buffer.read())
""")
    player.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.getenv("PATH"))
    panel = dc.DeviceCheck(None, settings, inputs)
    qtbot.addWidget(panel)
    panel.show()
    assert not panel.process and not panel.replay.isEnabled()
    panel.boxes["Speaker"].setCurrentText("Headphones")
    levels = []
    panel.level.valueChanged.connect(levels.append)
    panel.buttons["Audio"].click()
    qtbot.waitUntil(lambda: panel.process is None, timeout=10000)
    assert len(panel.sample) == dc.RATE * dc.SECONDS * 2 and max(levels) > 0
    panel.replay.click()
    qtbot.waitUntil(lambda: panel.process is None)
    assert player.with_suffix(".bin").read_bytes() == panel.sample
    panel.buttons["Speaker"].click()
    qtbot.waitUntil(lambda: panel.process is None)
    assert player.with_suffix(".bin").read_bytes() == dc.tone()
    panel.boxes["Audio"].setCurrentText("Silent")
    assert not panel.replay.isEnabled()
    panel.buttons["Audio"].click()
    qtbot.waitUntil(lambda: panel.process is None, timeout=10000)
    assert "muted" in panel.status.text()
    panel.accept()
    assert not panel.sample and not panel.buffer
    assert settings.value("devices/Speaker") == "Headphones"
    assert settings.value("devices/Audio") == "Silent"


def test_camera_stop_and_close(qtbot, settings, inputs):
    p = dc.DeviceCheck(None, settings, inputs)
    qtbot.addWidget(p)
    p.show()
    p.buttons["Camera"].click()
    qtbot.waitUntil(lambda: not p.preview.pixmap().isNull(), timeout=7000)
    assert not p.buttons["Audio"].isEnabled()
    p.stop.click()
    assert p.process is None and p.buttons["Audio"].isEnabled()
    p.buttons["Camera"].click()
    p.close()
    assert p.process is None and not p.limit.isActive()
    assert not settings.contains("devices/Camera")


def test_camera_failure_does_not_block_mic(qtbot, settings, inputs):
    inputs["Camera"]["Webcam"] = virtual("invalid_no_such_source")
    p = dc.DeviceCheck(None, settings, inputs)
    qtbot.addWidget(p)
    p.buttons["Camera"].click()
    qtbot.waitUntil(lambda: p.process is None, timeout=5000)
    assert "failed" in p.status.text() and p.buttons["Audio"].isEnabled()


def test_real_voice_button(qtbot, settings, inputs, tmp_path, monkeypatch):
    w = Studio()
    qtbot.addWidget(w)
    w.workspace = settings
    w.root = tmp_path
    w.saved = True
    w.confirm = lambda: True
    w.error = lambda error: pytest.fail(str(error))
    persistence.prepare(w.root)
    w.show()
    w.seek(25)

    def get_sources(size, voice_only=False):
        assert voice_only
        return inputs

    monkeypatch.setattr(capture, "devices", get_sources)

    def start():
        p = QApplication.activeModalWidget()
        assert p.voice_only and p.base == 0
        assert p.boxes["Audio"].currentText() == "Microphone"
        assert not p.camera.isVisible() and not p.retake.isVisible()
        p.boxes["Camera"].setCurrentIndex(1)
        p.delay.setValue(0)
        p.startButton.click()
        assert list(p.choices) == ["Audio"] and not p.checkButton.isEnabled()
        QTimer.singleShot(1400, p.finish)

    inputs["Audio"]["Microphone"].insert(0, "-re")
    QTimer.singleShot(200, start)
    next(
        b for b in w.narrator.findChildren(QPushButton) if b.text() == "Record my voice"
    ).click()
    assert [o.get("recording") for o in w.layers if o.get("recording")] == ["Audio"]
    assert w.layers[-1]["start"] == 0 and w.layers[-1]["length"] > 0
    qtbot.waitUntil(lambda: not w.lanes.tiles.pending, timeout=5000)


def test_device_label_preserves_id(qtbot, settings, inputs, monkeypatch):
    monkeypatch.setattr(
        dc,
        "pulse",
        lambda *args: "Source #1\n\tName: Microphone\n\tDescription: Dock microphone\n",
    )
    p = dc.DeviceCheck(None, settings, inputs)
    qtbot.addWidget(p)
    assert p.boxes["Audio"].currentText() == "Dock microphone"
    p.accept()
    assert settings.value("devices/Audio") == "Microphone"


def test_menu_and_no_hardware(qtbot, settings, monkeypatch, tmp_path):
    w = Studio()
    qtbot.addWidget(w)
    w.workspace = settings
    w.confirm = lambda: True
    empty = {key: {} for key in ("Audio", "Camera", "Screen", "System")}
    monkeypatch.setattr(capture, "devices", lambda size: empty)
    original = w.snapshot()

    def inspect():
        panel = QApplication.activeModalWidget()
        assert not panel.buttons["Audio"].isEnabled()
        assert not panel.buttons["Camera"].isEnabled()
        assert panel.buttons["Speaker"].isEnabled()
        assert not panel.process
        panel.reject()

    QTimer.singleShot(100, inspect)
    w.commands["Microphone, speakers and camera…"].trigger()
    assert original == w.snapshot()
    panel = capture.Recorder(w, empty, voice_only=True)
    qtbot.addWidget(panel)
    assert not panel.startButton.isEnabled()


def test_input_change_and_cancel(qtbot, settings, inputs):
    w = Studio()
    qtbot.addWidget(w)
    w.workspace = settings
    w.confirm = lambda: True
    p = capture.Recorder(w, inputs, voice_only=True)
    qtbot.addWidget(p)

    def save():
        panel = QApplication.activeModalWidget()
        assert "Camera" not in panel.boxes
        panel.boxes["Audio"].setCurrentText("Silent")
        panel.accept()

    QTimer.singleShot(60, save)
    p.checkButton.click()
    assert p.boxes["Audio"].currentData() == "Silent"
    assert p.boxes["Camera"].currentIndex() == 0
    normal = capture.Recorder(w, inputs)
    qtbot.addWidget(normal)
    assert normal.boxes["Audio"].itemData(1) == "Silent"
    assert not any(box.currentIndex() for box in normal.boxes.values())
