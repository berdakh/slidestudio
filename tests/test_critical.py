"""Linux release regressions. No user files, external services or real devices."""

import shutil
import pytest
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication
from slidestudio import persistence as db, tools, render
from slidestudio.domain import project
from slidestudio.diagnostic_log import Heartbeat
from slidestudio.reliability import Health
from slidestudio.studio import Studio


def test_stall_once_per_episode(caplog):
    secret = "private lecture body"
    h = Heartbeat(0)
    for tick in (9, 10, 12, 15):
        h.check(tick)
    h.check(16, True)
    assert h.count == 1
    h.check(27, True)
    assert h.count == 2
    assert secret not in caplog.text and __file__ not in caplog.text


def test_interrupted_import_and_save(tmp_path, monkeypatch):
    data = project()
    path = tmp_path / "manifest.json"
    db.write(path, data)
    original = path.read_bytes()

    def fail(*args):
        raise OSError(28, "Disk full")

    def partial(src, dst):
        dst.write(src.read(2))
        fail()

    monkeypatch.setattr(shutil, "copyfileobj", partial)
    with pytest.raises(OSError):
        db.ingest(tmp_path, path, data, {})
    assert not data["assets"] and not list((tmp_path / "assets").iterdir())
    monkeypatch.setattr(db.os, "replace", fail)
    with pytest.raises(OSError):
        db.write(path, dict(data, title="Uncommitted"))
    assert path.read_bytes() == original


def test_health_restore_and_privacy(tmp_path, monkeypatch, qtbot):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    w = Studio()
    w.confirm = lambda: True
    qtbot.addWidget(w)
    w.show()
    root = tmp_path / "private-lecture"
    d = project()
    d["title"] = "Secret research"
    db.checkpoint(root, d)
    db.checkpoint(root, dict(d, title="Next draft"))
    (root / "recovery/latest.json").write_text("damaged")
    w.commands["System health and recovery"].trigger()
    dialog = w.findChild(Health)
    assert dialog.isVisible() and not dialog.isModal()
    dialog.copy.click()
    summary = QApplication.clipboard().text()
    assert "MiB" in summary and str(tmp_path) not in summary and "Secret" not in summary
    assert "previous autosave" in dialog.items.item(0).text()
    dialog.items.setCurrentRow(0)
    dialog.restore.click()
    assert w.root == root and w.dirty and w.data["title"] == d["title"]


def test_fifty_slides_render(qapp, tmp_path):
    from pptx import Presentation
    from pptx.util import Inches
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE

    ppt = Presentation()
    ppt.slide_width, ppt.slide_height = Inches(40 / 3), Inches(7.5)
    colors = ["112233", "F7F4EF"]
    for i in range(50):
        page = ppt.slides.add_slide(ppt.slide_layouts[6])
        bg = page.background.fill
        bg.solid()
        bg.fore_color.rgb = RGBColor.from_string(colors[i % 2])
        shape = page.shapes.add_shape(MSO_SHAPE.RECTANGLE, *[Inches(2)] * 4)
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor.from_string("39B895")
        page.shapes.add_textbox(
            Inches(6), Inches(2), Inches(5), Inches(2)
        ).text = f"Lecture {i}"
    path = tmp_path / "mixed.pptx"
    ppt.save(path)
    for editable in [True, False]:
        if not editable and not shutil.which("soffice"):
            continue
        folder = tmp_path / str(editable)
        folder.mkdir()
        assert tools.deck(folder, path, editable) == 50
        data = db.read(folder / "manifest.json")
        for i, slide in enumerate(data["slides"]):
            image = QImage(1920, 1080, QImage.Format_RGB32)
            with QPainter(image) as painter:
                render.paint(painter, slide, data, folder, 0)
            for x, y, color in [
                (80, 80, colors[i % 2]),
                (1200, 520, colors[i % 2]),
                (480, 480, "39B895"),
            ]:
                assert image.pixelColor(x, y).name() == "#" + color.lower(), (
                    editable,
                    i,
                    x,
                    y,
                )


def test_recording_warning_preserves_tracks(qtbot, tmp_path, monkeypatch):
    from slidestudio import capture

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    w = Studio()
    qtbot.addWidget(w)
    w.confirm = lambda: True
    paths = [tmp_path / name for name in ("mic.wav", "monitor.wav")]
    for path in paths:
        path.write_bytes(b"unchanged")
    monkeypatch.setattr(
        capture.media,
        "probe",
        lambda path: dict(
            frames=100 if path == paths[0] else 109, width=0, height=0, audio=True
        ),
    )
    capture.insert_segments(
        w, [[("Audio", paths[0], 0), ("System", paths[1], 0)]], 0, "Top left"
    )
    assert "9 frames" in w.statusBar().currentMessage()
    assert [o["length"] for o in w.layers[-2:]] == [100, 109]
    assert all(p.read_bytes() == b"unchanged" for p in paths)


def test_flash_tone_sync(qapp, tmp_path):
    import wave
    import numpy as np
    from scripts.check_sync import verify_sync
    from slidestudio import media
    from slidestudio.domain import layer, slide
    from slidestudio.export import export

    path = tmp_path / "sync.wav"
    samples = np.zeros(6 * 24000, dtype="<i2")
    samples[24000:26400] = 12000 * np.sin(2 * np.pi * 440 * np.arange(2400) / 24000)
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, 24000, 0, "NONE", "NONE"))
        stream.writeframes(samples.tobytes())
    d = dict(project(), slides=[])
    meta = media.probe(path)
    key = db.ingest(tmp_path, path, d, meta)
    for i in range(13):
        marker = dict(
            layer("Rectangle"),
            x=0,
            y=0,
            w=240,
            h=240,
            start=30,
            length=30,
            color="#ffffff",
        )
        sound = media.clip(meta, key, "tone", 0)
        d["slides"].append(
            dict(slide(), frames=180, bg="#10233f", layers=[marker, sound])
        )
    out = tmp_path / "sync.mp4"
    export(d, tmp_path, out, 360, mode="cpu")
    verify_sync(out, 13)


def test_export_priority_is_local_to_worker(tmp_path, monkeypatch):
    import os
    from slidestudio import export

    priorities = []
    main = os.getpriority(os.PRIO_PROCESS, 0)

    def fake_export(*args):
        priorities.append(os.getpriority(os.PRIO_PROCESS, 0))

    monkeypatch.setattr(export, "export", fake_export)
    job = export.Job(project(), tmp_path, tmp_path / "out.mp4", 360)
    job.start()
    assert job.wait(5000) and not job.error
    assert os.getpriority(os.PRIO_PROCESS, 0) == main
    assert priorities == [min(19, main + 5)]
