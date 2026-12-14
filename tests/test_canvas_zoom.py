import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication

from slidestudio.studio import Studio


@pytest.fixture
def window(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    w = Studio()
    w.confirm = lambda: True
    qtbot.addWidget(w)
    w.show()
    w.activateWindow()
    qtbot.waitUntil(w.isActiveWindow)
    qtbot.wait(50)
    return w


def scroll(c, angle, point=None, mods=Qt.NoModifier, pixel=0):
    point = point or c.rect().center()
    e = QWheelEvent(
        point,
        c.mapToGlobal(point),
        QPoint(0, pixel),
        QPoint(0, angle),
        Qt.NoButton,
        mods,
        Qt.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(c, e)
    assert e.isAccepted()


def centered(c):
    center = c.origin + QPointF(960, 540) * c.scale
    assert abs(center.x() - c.width() / 2) < 0.01
    assert abs(center.y() - c.height() / 2) < 0.01


def test_wheel(window, qtbot):
    w = window
    c = w.canvas
    original = w.snapshot()
    scroll(c, 120)
    assert c.zoom == c.zoom_slider.value() == 105
    scroll(c, 120, mods=Qt.ControlModifier)
    assert c.zoom == 115
    scroll(c, -360)
    assert c.zoom == 100
    scroll(c, -60)
    assert c.zoom == 100
    scroll(c, -60)
    assert c.zoom == 95
    scroll(c, 0, pixel=-60)
    assert c.zoom == 90
    scroll(c, -120 * 40)
    assert c.zoom == 30
    centered(c)
    scroll(c, 120 * 80)
    assert c.zoom == 100
    scroll(c, 120 * 80)
    assert c.zoom == 300
    assert w.lanes.zoom == 1 and w.snapshot() == original and not w.dirty


def test_pointer_pan_and_shortcuts(window, qtbot):
    w = window
    c = w.canvas
    c.zoom_to(190)
    point = c.rect().center() + QPoint(66, -40)
    before = (QPointF(point) - c.origin) / c.scale
    scroll(c, 240, point)
    after = (QPointF(point) - c.origin) / c.scale
    assert c.zoom == 200 and (after - before).manhattanLength() < 0.001
    qtbot.mousePress(c, Qt.MiddleButton, pos=point)
    qtbot.mouseMove(c, point + QPoint(51, 38))
    qtbot.mouseRelease(c, Qt.MiddleButton, pos=point + QPoint(51, 38))
    assert c.pan.manhattanLength() > 30
    qtbot.keyClick(c, Qt.Key_0, Qt.ControlModifier | Qt.ShiftModifier)
    assert c.zoom == 200
    centered(c)
    qtbot.keyClick(c, Qt.Key_0, Qt.ControlModifier)
    assert c.zoom == 100
    centered(c)


@pytest.mark.parametrize(
    "width,height", [(1142, 651), (1169, 650), (780, 390), (1100, 380)]
)
def test_clipping_and_fit(window, qtbot, width, height):
    c = window.canvas
    c.setFixedSize(width, height)
    c.zoom_to(110)
    c.pan = QPointF(0, 105)
    c.grab()
    assert c.origin.y() <= 0 or c.pan.y() == 0
    qtbot.mouseClick(window.fit_slide, Qt.LeftButton)
    assert c.zoom == 100 and c.pan.isNull()
    c.pan = QPointF(-500, 200)
    c.grab()
    centered(c)
    assert c.origin.x() > 0 and c.origin.y() > 0
    assert c.origin.y() + 1080 * c.scale < height
    assert c.origin.x() + 1920 * c.scale < width
    c.zoom_to(250)
    c.pan = QPointF(9000, -9000)
    c.grab()
    assert c.origin.x() <= 0 and c.origin.y() + 1080 * c.scale >= height - 0.01


def test_text_edit_and_panel_resize(window, qtbot):
    w = window
    c = w.canvas
    scroll(c, 120 * 10)
    assert c.zoom == 150
    point = (c.origin + QPointF(800, 530) * c.scale).toPoint()
    qtbot.mouseDClick(c, Qt.LeftButton, pos=point)
    editor = c.editor
    assert editor is not None
    editor.setPlainText("Visible text")
    qtbot.keyClick(editor, Qt.Key_Return, Qt.ControlModifier)
    assert w.layers[0]["text"] == "Visible text"
    w.fit_slide.click()
    for visible in (False, True):
        w.timeline_dock.setVisible(visible)
        qtbot.wait(70)
        c.grab()
        centered(c)
        assert c.zoom == 100 and min(c.origin.x(), c.origin.y()) > 0
