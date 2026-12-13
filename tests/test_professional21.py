"""Exercise native editing paths and the session boundary without reading a host display."""

import os
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPointF, QRect, QSize, Qt
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtWidgets import QInputDialog, QToolButton

from slidestudio import domain, media_bin, persistence, workspace, x11
from slidestudio.slide_controls import InlineText
from slidestudio.studio import Studio


@pytest.fixture
def w(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    editor = Studio()
    editor.confirm = lambda: True
    editor.error = lambda e: pytest.fail(str(e))
    qtbot.addWidget(editor)
    editor.show()
    qtbot.waitExposed(editor)
    return editor


@pytest.mark.parametrize("dark", [True, False])
def test_controls(w, dark, qtbot):
    w.theme_button.setChecked(dark)
    w.resize(1366, 768)
    qtbot.wait(30)
    assert w.width() == 1366 and w.formatbar.isVisible()
    f = w.formatbar
    f.size.setValue(75)
    f.spacing.activated.emit(3)
    f.set_value(color="#cb2449", family="DejaVu Serif")
    for name in ("Italic", "Underline", "Center"):
        qtbot.mouseClick(f.toggles[name], Qt.LeftButton)
    assert w.obj["size"] == 75 and w.obj["align"] == "Center"
    assert w.obj["spacing"] == 150 and w.obj["italic"] and w.obj["underline"]
    assert w.obj["family"] == "DejaVu Serif" and w.obj["color"] == "#cb2449"
    assert not w.canvas.grab().isNull()
    persistence.validate(w.data)
    w.history(False)
    assert w.obj.get("align") != "Center"
    w.obj["locked"] = True
    workspace.sync(w)
    assert not f.isEnabled()


def test_floating_toolbar(w, qtbot):
    e = InlineText(w, w.obj, w.canvas.rect())
    w.canvas.editor = e
    c = e.textCursor()
    c.setPosition(0)
    c.setPosition(4, c.MoveMode.KeepAnchor)
    e.setTextCursor(c)
    assert e.floatbar.isVisible()
    buttons = e.floatbar.findChildren(QToolButton)
    qtbot.mouseClick(buttons[1], Qt.LeftButton)
    assert not e.done and e.textCursor().hasSelection()
    e.finish()
    assert w.obj["runs"][0] == [0, 4, {"italic": True}]
    w.history(False)
    assert not w.obj.get("runs")


def test_inspect_pin(w, qtbot):
    for pinned in (True, False):
        w.inspector.setCurrentIndex(0)
        w.pin.setChecked(pinned)
        qtbot.mouseClick(w.canvas, Qt.LeftButton, pos=w.canvas.rect().center())
        assert w.inspector.currentIndex() == int(not pinned)


def test_gallery(w, qtbot):
    w.gallery.popup(w.mapToGlobal(w.rect().center()))
    qtbot.wait(20)
    tiles = w.gallery.findChildren(QToolButton)
    assert len(tiles) == 5 and all(not b.icon().isNull() for b in tiles)
    qtbot.mouseClick(next(b for b in tiles if b.text() == "Two columns"), Qt.LeftButton)
    assert len(w.slides) == 2 and len(w.layers) == 3
    w.history(False)
    assert len(w.slides) == 1


def test_panels_and_size(w, qtbot):
    w.thumb_size.setValue(144)
    assert w.nav.iconSize().width() == 144
    w.thumb_size.setValue(106)
    before = w.canvas.height()
    b = next(
        b for b in w.statusBar().findChildren(QToolButton) if b.text() == "Timeline"
    )
    qtbot.mouseClick(b, Qt.LeftButton)
    qtbot.waitUntil(lambda: w.canvas.height() > before)
    assert w.timeline_dock.isHidden()
    qtbot.mouseClick(b, Qt.LeftButton)
    assert w.timeline_dock.isVisible()


def test_equal_gaps_and_snap(w, monkeypatch):
    w.layers[:] = [
        dict(domain.layer(), x=x, w=width, y=90, h=90)
        for x, width in [(100, 100), (370, 140), (800, 120)]
    ]
    w.refresh()
    w.handles.ids = {o["id"] for o in w.layers}
    monkeypatch.setattr(
        QInputDialog, "getItem", lambda *a: ("Equal horizontal gaps", True)
    )
    workspace.align(w)
    assert w.layers[1]["x"] == 430
    w.history(False)
    assert w.layers[1]["x"] == 370
    o = w.layers[1]
    w.handles.ids = {o["id"]}
    assert w.handles.snap([(o, o)], QPointF(58, 0)).x() == 60


def test_image_drop(w):
    persistence.prepare(w.root)
    image = QImage(125, 100, QImage.Format_RGB32)
    image.fill(Qt.green)
    source = w.root / "preview.png"
    assert image.save(str(source))
    key = persistence.ingest(w.root, source, w.data, {})
    w.inspector.setCurrentIndex(3)
    assert not w.library.item(0).icon().isNull()
    media_bin.place(w, key, QPointF(0, 0))
    assert w.obj["asset"] == key and w.obj["x"] == 0 and w.obj["y"] == 0
    assert persistence.check_assets(w.root, w.data) == 1
    w.history(False)
    assert len(w.layers) == 1
    media_bin.place(w, "missing")
    assert len(w.layers) == 1


def test_x11(monkeypatch):
    monkeypatch.setenv("DISPLAY", ":81")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    x11.configure([])
    assert os.environ["QT_QPA_PLATFORM"] == "xcb"
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    x11.configure([])
    assert os.environ["QT_QPA_PLATFORM"] == "offscreen"
    x11.configure(["--x11"])
    assert os.environ["QT_QPA_PLATFORM"] == "xcb"
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    with pytest.raises(SystemExit):
        x11.configure(["--x11"])


def test_monitor_offset(monkeypatch):
    from slidestudio import capture

    monkeypatch.setattr(x11, "native", lambda: True)
    monkeypatch.setattr(
        capture,
        "devices",
        lambda size: {"Screen": {"X11": ["-video_size", size, "-i", ":8"]}},
    )

    def screen(x, ratio):
        return SimpleNamespace(
            size=lambda: QSize(800, 600),
            geometry=lambda: QRect(x, 0, 800, 600),
            devicePixelRatio=lambda: ratio,
            name=lambda: "Screen",
        )

    a, b = screen(0, 1), screen(800, 2)
    monkeypatch.setattr(QGuiApplication, "screens", lambda: [a, b])
    result = x11.sources(SimpleNamespace(screen=lambda: b))
    assert list(result["Screen"].values()) == [
        ["-video_size", "1600x1200", "-i", ":8+800,0"],
        ["-video_size", "800x600", "-i", ":8+0,0"],
    ]
