from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage

from slidestudio import handwriting, ink_math
from slidestudio.ink import annotation
from slidestudio.studio import Studio


@pytest.fixture
def editor(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    w = Studio()
    qtbot.addWidget(w)
    w.confirm = lambda: True
    w.error = lambda message: pytest.fail(str(message))
    w.show()
    assert w.commands["Ink to LaTeX"] in w.drawing.menu.actions()
    return w


def test_pad_and_review(editor, qtbot, monkeypatch):
    w = editor
    d = ink_math.InkMath(w)
    qtbot.addWidget(d)
    d.show()
    before = w.snapshot()
    assert not d.read.isEnabled() and not d.insert.isEnabled()
    qtbot.mousePress(d.pad, Qt.LeftButton, pos=QPoint(120, 100))
    qtbot.mouseMove(d.pad, QPoint(165, 150))
    qtbot.mouseRelease(d.pad, Qt.LeftButton, pos=QPoint(210, 200))
    assert d.read.isEnabled()

    def mock_run(parent, req, done):
        assert req["mode"] == "ink_math"
        im = QImage(req["image"])
        assert im.pixelColor(0, 0).name() == "#ffffff"
        assert im.pixelColor(im.width() // 2, im.height() // 2).red() < 150
        done("x=4", None)

    monkeypatch.setattr(ink_math, "run", mock_run)
    d.read.click()
    assert d.code.toPlainText() == "x=4" and d.insert.isEnabled()
    qtbot.mouseClick(d.pad, Qt.RightButton)
    assert not d.read.isEnabled()
    d.reject()
    assert w.snapshot() == before


def test_existing_ink_and_insert(editor, qtbot):
    w = editor
    pen = annotation("Pen", 0, 100, 100)
    pen["points"].extend([[0, 150, 160], [25, 300, 300]])
    w.layers.extend(
        [
            pen,
            annotation("Highlighter", 0, 155, 88),
            dict(annotation("Pen", 0, 10, 10), hidden=True),
            annotation("Pen", 8, 15, 25),
        ]
    )
    strokes = ink_math.visible_ink(w)
    assert len(strokes) == 1 and len(strokes[0]) == 2
    d = ink_math.InkMath(w)
    qtbot.addWidget(d)
    d.pad.load(strokes)
    d.code.setPlainText(r"$x^2+1=0$")
    d.engine.setCurrentIndex(1)
    count = len(w.layers)
    d.insert.click()
    assert w.obj["formula"] == "x^2+1=0" and w.obj["kind"] == "Image"
    assert pen in w.layers and len(w.layers) == count + 1
    w.history(False)
    assert len(w.layers) == count and pen in w.layers


def test_offline_response(monkeypatch, tmp_path):
    monkeypatch.setattr(handwriting, "prepare_vision", lambda folder: None)
    monkeypatch.setattr(
        handwriting,
        "vision",
        lambda *a: SimpleNamespace(
            stdout="```latex\n" + r"\[\frac{1}{T}\]" + "\n```", returncode=0
        ),
    )
    assert handwriting.recognize(tmp_path, "x.png") == r"\frac{1}{T}"
    for bad in ("UNREADABLE", "", "x" * 601):
        with pytest.raises(ValueError):
            handwriting.clean(bad)


def test_open_from_draw(editor):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    opened = []

    def close():
        dialog = QApplication.activeModalWidget()
        opened.append(isinstance(dialog, ink_math.InkMath))
        dialog.reject()

    editor.drawing.choose("Pen")
    QTimer.singleShot(60, close)
    editor.commands["Ink to LaTeX"].trigger()
    assert opened == [True]
    assert editor.drawing.tool == "Select"


@pytest.mark.parametrize("latex", [True, False])
def test_double_click_ink_formula(editor, qtbot, monkeypatch, tmp_path, latex):
    from PySide6.QtCore import QPointF, QTimer
    from PySide6.QtWidgets import QApplication, QPlainTextEdit
    from slidestudio import lecture

    w = editor

    def render(parent, request, done):
        assert request["mode"] == ("latex" if latex else "math")
        image = QImage(220, 70, QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        assert image.save(str(tmp_path / "formula.png"))
        done(None, tmp_path)

    monkeypatch.setattr(ink_math, "run", render)
    monkeypatch.setattr(lecture, "run", render)
    ink_math.insert_equation(w, "H+Y", latex, lambda: None)
    obj = w.obj
    obj.update(x=200, y=250, start=10, length=120)
    w.seek(20)
    w.tracks.setCurrentRow(0)
    qtbot.wait(50)
    point = (w.canvas.origin + QPointF(420, 340) * w.canvas.scale).toPoint()
    seen = []

    def revise():
        dlg = QApplication.activeModalWidget()
        if dlg:
            box = dlg.findChild(QPlainTextEdit)
            seen.append((dlg.windowTitle(), box.toPlainText()))
            box.setPlainText("H+Y=Z")
            dlg.accept()

    QTimer.singleShot(60, revise)
    qtbot.mouseDClick(w.canvas, Qt.LeftButton, pos=point)
    assert seen == [("LaTeX equation" if latex else "MathText equation", "H+Y")]
    assert len(w.layers) == 2 and w.obj is obj and obj["formula"] == "H+Y=Z"
    assert (obj["x"], obj["y"], obj["start"], obj["length"]) == (200, 250, 10, 120)
    w.history(False)
    assert w.layers[-1]["formula"] == "H+Y"
