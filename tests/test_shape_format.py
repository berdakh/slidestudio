import pytest
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QColorDialog, QInputDialog, QToolButton

from slidestudio import domain, media, persistence, slide_io
from slidestudio.export import export
from slidestudio.studio import Studio


@pytest.fixture
def editor(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    w = Studio()
    w.confirm = lambda: True
    qtbot.addWidget(w)
    w.show()
    w.layers[:] = [domain.layer("Rectangle"), domain.layer("Ellipse")]
    w.sync(1)
    return w


def test_no_fill_inspector_and_history(editor, monkeypatch):
    w = editor
    w.inspector.setCurrentIndex(1)
    button = next(
        b for b in w.shape_panel.findChildren(QToolButton) if b.text() == "No Fill"
    )
    assert button.isVisible()
    button.click()
    assert w.obj["no_fill"] and w.obj["outline_color"] == w.obj["color"]
    assert not w.commands["No Outline"].isEnabled()
    w.history(False)
    assert "no_fill" not in w.layers[-1]
    w.history(True)
    w.sync(1)
    assert w.obj["no_fill"]
    monkeypatch.setattr(QColorDialog, "getColor", lambda *a: QColor("#1100aa"))
    monkeypatch.setattr(QInputDialog, "getInt", lambda *a: (12, True))
    w.commands["Outline Color"].trigger()
    w.commands["Line Width"].trigger()
    assert w.obj["outline_width"] == 12 and w.obj["outline_color"] == "#1100aa"
    w.commands["Copy style"].trigger()
    w.sync(0)
    w.commands["Apply style"].trigger()
    assert w.obj["no_fill"] and w.obj["outline_width"] == 12
    monkeypatch.setattr(QColorDialog, "getColor", lambda *a: QColor("#aaccee"))
    w.commands["Shape Fill"].trigger()
    assert not w.obj["no_fill"] and w.obj["color"] == "#aaccee"
    assert w.obj["outline_color"] == "#1100aa"
    w.commands["No Outline"].trigger()
    assert w.obj["outline_width"] == 0


def test_selection_and_lock(editor):
    w = editor
    w.layers.extend(
        [domain.layer("Text"), dict(domain.layer("Rectangle"), locked=True)]
    )
    w.handles.ids = {o["id"] for o in w.layers}
    w.commands["No Fill"].trigger()
    assert [bool(o.get("no_fill")) for o in w.layers] == [True, True, False, False]
    w.history(False)
    assert all("no_fill" not in o for o in w.layers)


def test_transparent_shapes_export(editor, tmp_path):
    w = editor
    w.s.update(frames=9, bg="#00ff00")
    for i, o in enumerate(w.layers):
        o.update(x=240 + i * 900, y=240, w=600, h=600, length=9, color="#0000ff")
    w.handles.ids = {o["id"] for o in w.layers}
    w.commands["No Fill"].trigger()
    project = tmp_path / "shapes.json"
    persistence.write(project, w.data)
    data = persistence.read(project)
    slide_io.snapshots(data, tmp_path, tmp_path / "slide.png", 0)
    image = QImage(str(tmp_path / "slide.png"))
    out = tmp_path / "video.mp4"
    export(data, tmp_path, out, 720)
    video = media.Decoder()(out, 4)
    for x in (540, 1440):
        assert image.pixelColor(x, 540).name() == "#00ff00"
        assert image.pixelColor(x, 240).name() == "#0000ff"
        assert video.pixelColor(x * 2 // 3, 360).green() > 210
        assert video.pixelColor(x * 2 // 3, 160).blue() > 180


def test_right_click_no_fill(editor):
    from PySide6.QtCore import QPointF, QTimer
    from PySide6.QtWidgets import QApplication

    from slidestudio import clipboard_ui

    w = editor
    w.tracks.setCurrentRow(0)

    def choose():
        menu = QApplication.activePopupWidget()
        menu.close()
        next(a for a in menu.actions() if a.text() == "No Fill").trigger()

    QTimer.singleShot(30, choose)
    pos = w.canvas.origin + QPointF(800, 500) * w.canvas.scale
    clipboard_ui.context(w, False, pos.toPoint())
    assert w.layers[1]["no_fill"] and "no_fill" not in w.layers[0]
