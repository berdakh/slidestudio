import os
import json
import subprocess
import wave
from pathlib import Path
import pytest
from PySide6.QtWidgets import QPushButton, QInputDialog
from PySide6.QtGui import QImage, QPainter
from slidestudio import (
    publishing as pub,
    production as prod,
    production_ui as ui,
    review,
    persistence as db,
    render,
)
from slidestudio.domain import layer, slide, project
from slidestudio.studio import Studio


@pytest.fixture
def w(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "teststate"))
    window = Studio()
    qtbot.addWidget(window)
    window.confirm = lambda: True
    window.error = lambda message: pytest.fail(str(message))
    window.show()
    return window


@pytest.mark.parametrize(
    "expr,speech",
    [
        ("x^2", "x squared"),
        ("x³", "x cubed"),
        ("x^3", "x cubed"),
        ("a+b", "a plus b"),
        ("x-y", "x minus y"),
        ("a*b", "a times b"),
        ("a/b", "a divided by b"),
        ("a=b", "a equals b"),
        ("x^4", "x to the power of 4"),
        (r"\alpha", "alpha"),
        ("β", "beta"),
        (r"\pi", "pi"),
        (r"\mu", "mu"),
        (r"\theta", "theta"),
        ("Δ", "delta"),
        (r"\sqrt{9}", "the square root of 9 end root"),
        ("x_{i}", "x subscript i"),
        (r"\frac{1}{T}", "the fraction 1 over T end fraction"),
        ("x>=y", "x greater than or equal to y"),
        ("a<=b", "a less than or equal to b"),
        ("a±b", "a plus or minus b"),
        ("x^20", "x to the power of 20"),
        (r"x^{n+1}", "x to the power of n plus 1"),
        ("π≈3.14", "pi approximately 3.14"),
        (
            r"\frac{\sqrt{x}}{2}",
            "the fraction the square root of x end root over 2 end fraction",
        ),
    ],
)
def test_math(expr, speech):
    assert prod.read_math(expr) == speech


@pytest.mark.parametrize(
    "frame,expected",
    [
        (0, "00:00:00,000"),
        (1, "00:00:00,033"),
        (2, "00:00:00,067"),
        (29, "00:00:00,967"),
        (30, "00:00:01,000"),
        (1799, "00:00:59,967"),
        (1800, "00:01:00,000"),
        (107999, "00:59:59,967"),
        (108000, "01:00:00,000"),
        (2700000, "25:00:00,000"),
    ],
)
def test_clock(frame, expected):
    assert pub.stamp(frame) == expected


@pytest.mark.parametrize(
    "line,n",
    [
        ("First. Second.", 2),
        ("1.25 Hz.", 1),
        ("Two\nlines", 2),
        ("Hello! Next?", 2),
        ("  ", 0),
        ("¿Cómo? Oui.", 2),
    ],
)
def test_segmentation(line, n):
    assert len(prod.sentences(line)) == n


def test_chapters():
    d = dict(slides=[dict(title="A=#;\nB", frames=32), dict(title="", frames=28)])
    assert list(pub.chapters(d)) == [(0, 32, "A=#; B"), (32, 60, "Slide 2")]
    assert r"A\=\#\; B" in pub.metadata(d)
    assert "00:00:01  Slide 2" in pub.timestamps(d)


def test_srt():
    a = slide()
    a["frames"] = 30
    b = slide()
    b["frames"] = 15
    b["layers"] = [
        dict(layer("Text", label), caption=True, start=start, hidden=hidden)
        for label, start, hidden in [
            ("B", 8, False),
            ("X", 10, True),
            ("A", 0, False),
            ("Y", 15, False),
        ]
    ]
    text = pub.subtitles(dict(slides=[a, b]))
    assert text.startswith("1\n00:00:01,000 --> 00:00:01,500\nA")
    assert "00:00:01,267 --> 00:00:01,500\nB" in text and text.count("-->") == 2


def test_targets():
    s = slide()
    s["layers"] = [
        dict(layer(), auto=True),
        dict(layer(), hidden=True),
        dict(
            layer("Image"), regions=[["Voltage", 0.25, 0.75]], x=10, y=10, w=100, h=100
        ),
        dict(layer("Image"), formula="E=hf"),
    ]
    assert prod.regions(s) == [["Voltage", 1, -1, 35, 85], ["E=hf", 2, -1, 140, 520]]


@pytest.mark.parametrize(
    "caption,reveal,focus",
    [(a, b, c) for a in (True, False) for b in (True, False) for c in (True, False)],
)
def test_cues(caption, reveal, focus):
    s = slide()
    o = layer("Text", "Period\nFrequency")
    s["layers"] = [o]
    result = dict(
        script="Frequency. Period.",
        anchors=prod.regions(s),
        times=[[0, 24000], [24000, 48000]],
        picks=[1, 0] if focus else [],
    )
    prod.decorate(s, layer("Audio"), result, caption, reveal)
    assert sum(x.get("caption", False) for x in s["layers"]) == 2 * caption
    assert sum(x["kind"] == "Ink" for x in s["layers"]) == 2 * focus
    assert (
        o.get("reveals") == ([30, 0] if focus else [0, 30])
        if reveal
        else "reveals" not in o
    )
    assert all(x["start"] + x["length"] <= 300 for x in s["layers"])


def test_render_reveal():
    s = slide()
    s["layers"] = [dict(layer("Text", "First\nSecond"), reveals=[0, 30])]

    def frame(t):
        im = QImage(480, 270, QImage.Format_RGB32)
        with QPainter(im) as p:
            p.scale(0.25, 0.25)
            render.paint(p, s, {}, None, t)
        return im

    assert frame(0) == frame(29) and frame(29) != frame(30)


def test_obsolete_audio_and_conflicts(tmp_path):
    d = project()
    s = d["slides"][0]
    s["notes"] = "Test"
    s["layers"] = [dict(layer(), caption=True) for _ in range(2)]
    issues = str(review.inspect(d, tmp_path))
    assert "Overlapping captions" in issues and "without audible" in issues


def test_dark(w):
    btn = next(b for b in w.findChildren(QPushButton) if b.text() == "Light mode")
    btn.click()
    assert not w.dark and btn.text() == "Dark mode"
    btn.click()
    assert w.dark
    from PySide6.QtGui import QIcon
    from pathlib import Path
    import re

    images = re.findall(r'url\("([^"]+)"\)', w.styleSheet())
    assert len(images) == 3 and all(Path(p).is_file() for p in images)
    assert all(not QIcon(p).pixmap(10, 6).isNull() for p in images)


def test_equation_ui(w, monkeypatch):
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("x^2", True))
    monkeypatch.setattr(ui.script_editor, "edit", lambda *a: (a[-1], True))
    w.commands["Read equation"].trigger()
    assert w.s["notes"] == "x squared"
    w.history(False)
    assert not w.s.get("notes")


def test_background_snapshot(w, qtbot, tmp_path):
    path = tmp_path / "lecture.mp4"
    w.s.update(title="First", frames=60)
    ui.background(w, w.data, path, 360)
    w.new()
    w.s.update(title="Second")
    qtbot.waitUntil(lambda: w.job is None, timeout=15000)
    chapters = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_chapters", "-of", "json", str(path)]
        )
    )["chapters"]
    assert chapters[0]["tags"]["title"] == "First" and w.s["title"] == "Second"


def test_cancel_background(w, qtbot, tmp_path):
    path = tmp_path / "cancel.mp4"
    w.s["frames"] = 108000
    ui.background(w, w.data, path, 360)
    assert not w.close()
    w.job.requestInterruption()
    qtbot.waitUntil(lambda: w.job is None, timeout=12000)
    assert not path.exists()


def test_legacy(example_root):
    root = example_root("beamer-example")
    d = db.read(root / "manifest.json")
    assert db.check_assets(root, d) == 4
    assert len(list(pub.chapters(d))) == 2


@pytest.mark.skipif(os.getenv("TEST_AI") != "1", reason="Local Kokoro, MiniLM, Whisper")
def test_real_production(w, monkeypatch, qtbot, tmp_path):
    w.s["notes"] = "Voltage changes. Frequency is measured in hertz."
    w.layers[0].update(text="Voltage changes\nFrequency", deck=True)
    ui.render(
        w,
        w.slides,
        "af_heart",
        True,
        True,
        True,
        path=tmp_path / "output.mp4",
        height=360,
    )
    qtbot.waitUntil(lambda: w.job is None, timeout=20000)
    assert (tmp_path / "output.mp4").is_file()
    assert [o["text"] for o in w.layers if o.get("caption")] == [
        "Pay attention to both the value and its units.",
        "Voltage changes.",
        "Frequency is measured in hertz.",
    ]
    assert any(o.get("tool") == "Laser" for o in w.layers)

    def take():
        voice = next(o for o in w.layers if o.get("produced"))
        with wave.open(str(w.root / w.data["assets"][voice["asset"]]["path"])) as f:
            return f.readframes(voice["times"][0][1]), f.readframes(f.getnframes())

    before = take()
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a: ("2  Frequency", True))
    monkeypatch.setattr(
        QInputDialog, "getText", lambda *a, **kw: ("One cycle per second.", True)
    )
    ui.retake(w)
    after = take()
    assert before[0] == after[0] and before[1] != after[1]
    assert "One cycle per second." in pub.subtitles(w.data)
    w.s["notes"] = "Completely unrelated material about sailing boats."
    assert "Whisper script match" in str(review.speech_review(w.data, w.root))


def test_production_button(w, monkeypatch, tmp_path):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    calls = []
    monkeypatch.setattr(ui, "render", lambda *args: calls.append(args))
    monkeypatch.setattr(ui, "target", lambda win: tmp_path / "final.mp4")
    QTimer.singleShot(10, lambda: QApplication.activeModalWidget().accept())
    w.commands["Produce lecture"].trigger()
    assert calls[0][1:] == (
        w.slides,
        "af_heart",
        True,
        True,
        True,
        30,
        tmp_path / "final.mp4",
        720,
    )


@pytest.mark.parametrize(
    "scope, name, count",
    [
        ("Entire lecture", "Signals.mp4", 3),
        ("Current slide", "Signals - Slide 02.mp4", 1),
        ("Range", "Signals - Slides 02-03.mp4", 2),
        ("One MP4 per slide", "Signals - Slides", 3),
    ],
)
def test_mp4_export_defaults_to_saved_project(w, monkeypatch, tmp_path, scope, name, count):
    from PySide6.QtWidgets import QFileDialog

    w.root = tmp_path / "Signals"
    w.root.mkdir()
    w.saved = True
    w.slides.extend([slide(), slide()])
    w.refresh()
    w.select(1)
    item_choices = iter([scope, "720"])
    monkeypatch.setattr(QInputDialog, "getItem", lambda *args: (next(item_choices), True))
    slide_choices = iter([2, 3])
    monkeypatch.setattr(QInputDialog, "getInt", lambda *args: (next(slide_choices), True))
    received = []

    def choose_file(parent, title, suggestion, filters):
        assert Path(suggestion) == w.root / name
        return suggestion, filters

    def choose_parent(parent, title, folder):
        assert Path(folder) == w.root
        return folder

    monkeypatch.setattr(QFileDialog, "getSaveFileName", choose_file)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", choose_parent)
    monkeypatch.setattr(ui, "background", lambda window, data, path, height: received.append(
        (data["slides"], path, height)
    ))
    w.publish()
    (slides, destination, height), = received
    assert len(slides) == count and height == 720
    assert destination == w.root / name
    if scope == "One MP4 per slide":
        assert destination.is_dir() and not list(destination.iterdir())


def test_mp4_suggestion_skips_files_and_queued_destinations(w, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog
    from slidestudio import recording_folders
    from slidestudio.queue_ui import queue

    monkeypatch.setattr(recording_folders, "project_directory", lambda settings: tmp_path)
    w.data["title"] = "Signals: Lab 1"
    existing = tmp_path / "Signals Lab 1.mp4"
    existing.write_bytes(b"existing video")
    exports = queue(w)
    exports.pause.setChecked(True)
    reserved = tmp_path / "Signals Lab 1 (2).mp4"
    exports.add(w.data, reserved, 720)
    suggested = []

    def cancel(parent, title, path, filters):
        suggested.append(Path(path))
        return "", filters

    monkeypatch.setattr(QFileDialog, "getSaveFileName", cancel)
    assert ui.target(w) is None
    assert suggested == [tmp_path / "Signals Lab 1 (3).mp4"]
    assert existing.read_bytes() == b"existing video"
    assert sorted(tmp_path.glob("*.mp4")) == [existing]
    exports.cancel()


def test_chapter_search(w):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QLineEdit

    w.change("new")
    w.s["notes"] = "Frequency in hertz"
    w.nav.setCurrentRow(0)

    def choose():
        d = QApplication.activeModalWidget()
        d.findChild(QLineEdit).setText("HERTZ")
        next(
            b for b in d.findChildren(QPushButton) if b.text() == "Go to slide"
        ).click()

    QTimer.singleShot(10, choose)
    w.commands["Chapters"].trigger()
    assert w.i == 1


@pytest.mark.parametrize("srt", [True, False])
def test_text_export(w, tmp_path, srt, monkeypatch):
    path = tmp_path / ("test.srt" if srt else "test.txt")
    w.layers[0].update(caption=True, text="Alpha")
    monkeypatch.setattr(
        ui.QFileDialog, "getSaveFileName", lambda *args: (str(path), "")
    )
    ui.save_text(w, srt)
    assert path.read_text() == (
        pub.subtitles(w.data) if srt else pub.timestamps(w.data)
    )
    errors = []
    w.error = errors.append
    ui.save_text(w, srt)
    assert isinstance(errors[0], FileExistsError)


@pytest.mark.skipif(os.getenv("TEST_AI") != "1", reason="Local Kokoro")
def test_preview(w, monkeypatch):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    monkeypatch.setattr(ui.script_editor, "edit", lambda *a: ("Welcome.", True))
    original = ui.run
    frames = []

    def check(win, request, callback):
        def done(result, path):
            with wave.open(str(path / "Narration.wav")) as f:
                frames.append(f.getnframes())
            QTimer.singleShot(140, lambda: QApplication.activeModalWidget().accept())
            callback(result, path)

        original(win, request, done)

    monkeypatch.setattr(ui, "run", check)
    ui.preview(w)
    assert frames[0] > 1000 and not w.data["assets"]


def test_saved_example(example_root):
    root = example_root("signal-example")
    data = db.read(root / "manifest.json")
    assert db.check_assets(root, data) == 3
    assert pub.subtitles(data) == (root / "lecture.srt").read_text()
    assert pub.timestamps(data) == (root / "chapters.txt").read_text()
