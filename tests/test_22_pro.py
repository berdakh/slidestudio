import subprocess

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
)

from slidestudio import audio_review as audio
from slidestudio import diagram_assistant as diagrams
from slidestudio import domain, media, render
from slidestudio import persistence as db
from slidestudio import scientific_plot as plots
from slidestudio.equation_library import Library
from slidestudio.export import export
from slidestudio.ink import annotation
from slidestudio.studio import Studio


@pytest.fixture
def w(tmp_path, qtbot, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    editor = Studio()
    editor.root = tmp_path
    editor.saved = True
    db.prepare(tmp_path)
    editor.confirm = lambda: True
    editor.error = lambda message: pytest.fail(str(message))
    qtbot.addWidget(editor)
    editor.show()
    qtbot.waitExposed(editor)
    return editor


def test_lens_export(w, tmp_path):
    w.s["frames"] = 12
    block = dict(
        domain.layer("Rectangle"),
        x=1000,
        y=470,
        w=180,
        h=140,
        color="#003377",
        length=12,
    )
    lens = annotation("Magnifier", 3, 960, 540)
    lens["length"] = 5
    w.layers[:] = [block, lens]
    out = tmp_path / "lens.mp4"
    export(w.data, w.root, out, 720)
    decode = media.Decoder()
    for frame, bright in [(2, False), (3, True), (7, True), (8, False)]:
        im = decode(out, frame)
        assert (im.pixelColor(680, 360).red() > 220) == bright


@pytest.mark.parametrize("kind", plots.PRESETS)
def test_plot_roundtrip(kind, w, tmp_path):
    spec = plots.plot(kind, plots.PRESETS[kind], 5)
    w.layers[:] = [dict(domain.layer("Plot"), plot=spec, x=0, y=0, w=1440, h=800)]
    path = tmp_path / "lesson.json"
    db.write(path, w.data)
    data = db.read(path)
    im = QImage(1920, 1080, QImage.Format_RGB32)
    with QPainter(im) as painter:
        render.paint(painter, data["slides"][0], data, tmp_path, 0)
    assert im.pixelColor(5, 5).name() == "#f8fafc"
    assert im.pixelColor(720, 400) != im.pixelColor(5, 5)


def test_plot_editor(w):
    def submit():
        d = QApplication.activeModalWidget()
        d.findChild(QLineEdit).setText("cos(x)")
        next(
            b for b in d.findChildren(QPushButton) if b.text() == "Insert plot"
        ).click()

    QTimer.singleShot(80, submit)
    w.commands["Scientific Drawing"].trigger()
    assert w.obj["plot"]["expression"] == "cos(x)"
    assert w.obj["plot"]["points"][400] == [0, 1]
    assert plots.plot("Function", "1/x", 2)["points"][400] is None
    with pytest.raises(TypeError):
        plots.plot("Function", "x.real", 5)


def test_library_across_projects(w, qtbot, tmp_path):
    lib = Library(w)
    qtbot.addWidget(lib)
    lib.name.setText("Period")
    lib.engine.setCurrentIndex(1)
    lib.source.setPlainText(r"f=\frac{1}{T}")
    lib.save()
    lib.reject()
    w.reset(domain.project(), tmp_path, True)
    copy = Library(w)
    qtbot.addWidget(copy)
    assert copy.source.toPlainText() == r"f=\frac{1}{T}"
    copy.insert()
    assert w.obj["formula"] == r"f=\frac{1}{T}" and not w.obj["latex"]
    assert db.check_assets(w.root, w.data) == 1
    w.history(False)
    assert len(w.layers) == 1


def test_speech_candidates_and_edits():
    words = [
        (i * 6, i * 6 + 5, t)
        for i, t in enumerate(["Um,", "the", "signal", "the", "signal", "changes"])
    ]
    assert audio.speech_suggestions(words) == [
        [0, 5, "Filler • Um,"],
        [18, 29, "Repeated • the signal"],
    ]
    audio_layer = dict(domain.layer("Audio"), length=100, start=10, offset=25)
    s = dict(domain.slide(), layers=[audio_layer, domain.layer()])
    trial = audio.edited(s, 0, [(10, 20), (18, 25), (55, 65)])
    assert [(o["start"], o["offset"], o["length"]) for o in trial["layers"][:-1]] == [
        (10, 25, 10),
        (20, 50, 30),
        (50, 90, 35),
    ]
    assert s["layers"][0]["length"] == 100
    assert audio.edited(s, 0, [(10, 20)], True)["frames"] == 290
    audio_layer["locked"] = True
    with pytest.raises(ValueError):
        audio.edited(s, 0, [(0, 10)])


def test_real_silence(tmp_path):
    path = tmp_path / "speech.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=duration=1",
            "-af",
            "apad=pad_dur=1",
            str(path),
        ],
        check=True,
    )
    assert audio.analyze(str(path), 0, 60, False) == [[35, 55, "Quiet interval"]]


@pytest.mark.parametrize("vertical", [True, False])
def test_diagram(w, vertical):
    items = diagrams.diagram("Acquisition → Filter → Spectrum", 240, vertical)
    assert len(items) == 8
    assert {item["kind"] for item in items} == {"Rectangle", "Text"}
    assert all(
        not item["locked"]
        and item["length"] == 240
        and item["x"] + item["w"] <= 1920
        and item["y"] + item["h"] <= 1080
        for item in items
    )
    w.layers[:] = items
    db.validate(w.data)
    with pytest.raises(ValueError):
        diagrams.diagram("only one", 10)


def test_diagram_insert_undo(w):
    def click():
        d = QApplication.activeModalWidget()
        next(
            b for b in d.findChildren(QPushButton) if b.text() == "Insert diagram"
        ).click()

    QTimer.singleShot(80, click)
    w.commands["AI Diagram"].trigger()
    assert len(w.layers) == 15
    w.history(False)
    assert len(w.layers) == 1


def test_diagram_label_fit(w):
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QFont, QFontMetricsF

    items = diagrams.diagram("Electrodes → Preprocessing → Spectrum visualization → Review → Publish", 300)
    labels = items[1::3]
    assert len({o["size"] for o in labels}) == 1
    for obj in labels:
        font = QFont("DejaVu Sans")
        font.setBold(True)
        font.setPixelSize(obj["size"])
        rect = QRectF(0, 0, obj["w"], obj["h"])
        bounds = QFontMetricsF(font).boundingRect(rect, Qt.TextWordWrap, obj["text"])
        assert rect.contains(bounds)


def test_magnifier_single_fade(w):
    w.layers[:] = [annotation("Magnifier", 0, 960, 540)]
    w.layers[0]["length"] = 15
    w.s["dip"] = 10
    im = QImage(1920, 1080, QImage.Format_RGB32)
    with QPainter(im) as painter:
        render.paint(painter, w.s, w.data, w.root, 5)
    assert im.pixelColor(960, 540) == im.pixelColor(50, 50)


def test_fade_white_dialog_and_render(w, tmp_path):
    from slidestudio.export import step

    w.s.update(frames=30, bg="#406080", layers=[], dip=8)
    shown = {}

    def adjust():
        dialog = QApplication.activeModalWidget()
        try:
            effect = dialog.findChild(QComboBox)
            duration = dialog.findChild(QSpinBox)
            shown["original"] = (effect.currentText(), duration.value())
            effect.setCurrentText("Fade white")
            duration.setValue(10)
            preview = next(
                b for b in dialog.findChildren(QPushButton) if b.text() == "Preview"
            )
            preview.click()
            picture = next(
                label
                for label in dialog.findChildren(QLabel)
                if label.accessibleName() == "Slide transition preview"
            )
            shown["preview"] = picture.pixmap().toImage().pixelColor(0, 0).name()
            shown["before_accept"] = w.s.get("dip_color")
        finally:
            dialog.accept()

    QTimer.singleShot(0, adjust)
    w.commands["Slide fade"].trigger()
    assert shown == {
        "original": ("Fade black", 8),
        "preview": "#ffffff",
        "before_accept": None,
    }
    assert w.s["dip"] == 10
    assert step(w.data) == 1
    path = tmp_path / "manifest.json"
    db.write(path, w.data)
    data = db.read(path)
    slide = data["slides"][0]
    assert slide["dip_color"] == "white"
    image = QImage(1920, 1080, QImage.Format_RGB32)
    for frame, expected in [(0, "#ffffff"), (10, "#406080"), (29, "#ffffff")]:
        with QPainter(image) as painter:
            render.paint(painter, slide, data, w.root, frame)
        assert image.pixelColor(0, 0).name() == expected

    w.history(False)
    assert w.s["dip"] == 8 and "dip_color" not in w.s
