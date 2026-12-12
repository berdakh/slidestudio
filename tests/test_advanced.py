import subprocess, os
from pathlib import Path
import pytest
from PySide6.QtWidgets import QInputDialog, QMessageBox, QDialog, QSpinBox, QCheckBox
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPainter, QImage, QColor
from slidestudio import editing as ed, media, persistence as db, advanced
from slidestudio.studio import Studio
from slidestudio.render import paint
from slidestudio.domain import slide, layer
from slidestudio.export import export


@pytest.fixture
def win(qtbot, tmp_path):
    w = Studio()
    qtbot.addWidget(w)
    w.show()
    w.root = tmp_path / "project"
    w.saved = True
    w.confirm = lambda: True
    w.error = lambda msg: pytest.fail(str(msg))
    return w


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=red:s=320x180:r=30:d=2",
            "-f",
            "lavfi",
            "-i",
            "sine=d=2",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-c:a",
            "aac",
            str(path),
        ],
        check=True,
    )
    return path


@pytest.mark.parametrize("speed", [0.5, 0.75, 1.25, 1.5, 2])
def test_speed(speed, source, tmp_path):
    before = source.read_bytes()
    clip = ed.speed_copy(tmp_path, str(source), "Video", 10, 45, speed, True)
    info = media.probe(tmp_path / clip)
    assert abs(info["frames"] - 45 / speed) <= 3 and info["audio"]
    assert source.read_bytes() == before


def test_speed_ui(win, source, monkeypatch):
    win.attach(source, 3)
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a: ("2.0", True))
    win.commands["Speed"].trigger()
    assert abs(win.obj["length"] - 30) <= 2
    win.seek(8)
    win.commands["Freeze"].trigger()
    assert win.obj["kind"] == "Image" and win.obj["start"] == 8
    assert (win.root / win.data["assets"][win.obj["asset"]]["path"]).is_file()
    win.history(False)
    assert win.obj["kind"] == "Video"


def test_link(win, monkeypatch):
    win.layers[:] = [
        dict(layer(), start=10, length=60),
        dict(layer(), start=20, length=80),
    ]
    win.sync(0)
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a: (a[3][0], True))
    win.commands["Link"].trigger()
    assert win.layers[0]["group"] == win.layers[1]["group"]
    assert ed.move_group(win.layers, win.obj, -30, 300) == -10
    assert [x["start"] for x in win.layers] == [0, 10]
    win.seek(35)
    win.split()
    assert [o["length"] for o in win.layers] == [35, 25, 25, 55]
    assert win.layers[1]["group"] == win.layers[3]["group"] != win.layers[0]["group"]
    win.commands["Unlink"].trigger()
    assert not win.obj.get("group")
    win.history(False)
    assert win.layers[1]["group"]


def test_ripple_ui(win, monkeypatch):
    win.layers.append(dict(layer(), start=60, length=90))
    win.sync(1)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    win.commands["Ripple delete"].trigger()
    assert win.s["frames"] == 210 and [o["offset"] for o in win.layers] == [0, 150]
    win.history(False)
    assert win.s["frames"] == 300


@pytest.mark.parametrize("start,end", [(0, 30), (10, 40), (30, 60), (25, 45), (20, 21)])
def test_ripple_mapping(start, end):
    s = slide()
    s.update(frames=60, markers=[dict(label="m", time=55)])
    s["layers"] = [
        dict(layer(), start=i, length=10, offset=i) for i in range(0, 60, 10)
    ]
    ed.ripple(s, start, end)
    actual = [
        (item["start"] + i, item["offset"] + i)
        for item in s["layers"]
        for i in range(item["length"])
    ]
    assert actual == list(enumerate([i for i in range(60) if not start <= i < end]))
    assert len(s["markers"]) == int(end <= 55)
    s["layers"][0]["locked"] = True
    with pytest.raises(ValueError):
        ed.ripple(s, 0, 1)


def test_markers(win, monkeypatch):
    win.seek(25)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("Intro", True))
    win.commands["Marker"].trigger()
    win.seek(15)
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a: (a[3][0], True))
    win.commands["Jump to marker"].trigger()
    assert win.t == 25
    assert (
        win.save()
        and db.read(win.root / "manifest.json")["slides"][0]["markers"][0]["label"]
        == "Intro"
    )


def test_keyframes(win, tmp_path):
    win.s["frames"] = 30
    win.layers[0].update(
        kind="Rectangle", color="#ff0000", x=0, y=0, w=320, h=240, length=30
    )
    win.commands["Set keyframe"].trigger()
    win.seek(20)
    win.fields["x"].setValue(1200)
    win.commands["Set keyframe"].trigger()
    assert ed.evaluate(win.obj, 10)["x"] == 600
    out = tmp_path / "keys.mp4"
    export(win.data, win.root, out, 720)
    dec = media.Decoder()
    assert dec(out, 10).pixelColor(460, 70).green() < 20
    assert dec(out, 0).pixelColor(460, 70).green() > 220
    win.commands["Clear keys"].trigger()
    assert "keys" not in win.obj


def test_fades_solo(win, source, tmp_path):
    import numpy as np

    win.attach(source, 0)
    win.detach_audio()
    win.obj.update(fade_in=15, fade_out=15, solo=True)
    win.s["frames"] = 60
    win.layers.append(dict(win.obj, id="second", solo=False, fade_in=0, fade_out=0))
    win.layers[1]["fade_in"] = 15
    assert not ed.allowed(win.s, win.layers[-1])
    out = tmp_path / "mix.mp4"
    export(win.data, win.root, out, 720)
    data = np.frombuffer(
        subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(out),
                "-ar",
                "48000",
                "-ac",
                "1",
                "-f",
                "f32le",
                "-",
            ]
        ),
        dtype="<f4",
    )
    assert (
        max(abs(data[:1600])) < 0.02
        and max(abs(data[36000:38000])) > 0.05
        and max(abs(data[94500:])) < 0.02
    )
    assert media.Decoder()(out, 0).pixelColor(10, 10).green() > 220
    assert ed.envelope(win.obj, 3) == pytest.approx(0.2)
    win.commands["Mute"].trigger()
    assert win.obj["mute"]
    win.commands["Solo"].trigger()
    assert ed.allowed(win.s, win.layers[-1])


def test_mask_settings(win, tmp_path, monkeypatch):
    path = tmp_path / "sample.png"
    image = QImage(100, 100, QImage.Format_RGB32)
    image.fill(QColor("red"))
    p = QPainter(image)
    p.fillRect(50, 0, 50, 100, QColor("blue"))
    p.end()
    assert image.save(str(path))
    win.obj.update(
        kind="Image",
        x=0,
        y=0,
        w=200,
        h=200,
        asset=db.ingest(win.root, path, win.data, {}),
    )

    def choose(d):
        for box in d.findChildren(QCheckBox):
            box.setChecked(True)
        d.findChildren(QSpinBox)[-1].setValue(10)
        return 1

    monkeypatch.setattr(QDialog, "exec", choose)
    advanced.panel(win)
    assert win.obj["crop"] == 10

    def frame(t):
        canvas = QImage(1920, 1080, QImage.Format_RGB32)
        p = QPainter(canvas)
        paint(p, win.s, win.data, win.root, t)
        p.end()
        return canvas

    assert frame(10).pixelColor(2, 2) == QColor("white")
    assert frame(10).pixelColor(50, 100) == QColor("blue")
    monkeypatch.setattr(QInputDialog, "getInt", lambda *args: (6, True))
    win.commands["Slide fade"].trigger()
    assert frame(0).pixelColor(50, 100) == QColor("black")


def test_continuous(win, qtbot):
    win.s["frames"] = 8
    win.change("copy")
    win.nav.setCurrentRow(0)
    win.commands["Play through"].trigger()
    qtbot.waitUntil(lambda: win.i == 1 and not win.tick.isActive(), timeout=2000)
    assert win.t == 7
