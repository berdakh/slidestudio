import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, QTimer, Qt
from PySide6.QtGui import QInputDevice, QPointingDevice, QTabletEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QInputDialog, QPlainTextEdit

from slidestudio import domain
from slidestudio.presentation import Presentation
from slidestudio.studio import Studio
from slidestudio.x11 import ordered_screens


@pytest.fixture
def deck(qtbot, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    editor = Studio()
    qtbot.addWidget(editor)
    editor.slides[:] = [
        dict(domain.slide(), bg="#244c70", notes="Private opening", dip=12),
        dict(domain.slide(), bg="#ff0000", notes="Omitted", omit=True),
        dict(domain.slide(), bg="#358360", notes="Private closing"),
    ]
    editor.refresh()
    editor.show()
    return editor


def test_present_from_current_on_editor_display(deck, monkeypatch):
    monkeypatch.setattr(
        QInputDialog, "getItem", lambda *args: (args[3][0], True)
    )
    deck.select(2)
    shown = []

    def inspect():
        session = deck.findChildren(Presentation)[-1]
        try:
            shown.append(
                (session.isFullScreen(), session.audience.slide, session.stage)
            )
            session.activateWindow()
            QTest.qWaitForWindowActive(session, 500)
            QTest.keyClick(session, Qt.Key_Left)
            shown.append(session.audience.slide)
        finally:
            session.reject()

    QTimer.singleShot(80, inspect)
    deck.commands["Present"].trigger()
    assert shown == [(True, deck.slides[2], None), deck.slides[0]]
    assert deck.i == 2 and not deck.dirty


def test_presenter_notes_are_private(deck, monkeypatch):
    screens = ordered_screens(deck)
    if len(screens) < 2:
        pytest.skip("Presenter privacy check needs a second display")
    portrait = next(
        (s for s in screens if s.geometry().height() > s.geometry().width()), screens[-1]
    )
    deck.windowHandle().setScreen(portrait)
    deck.windowHandle().setPosition(portrait.availableGeometry().topLeft())
    QTest.qWait(50)
    screens = ordered_screens(deck)
    assert screens[0] == portrait
    monkeypatch.setattr(
        QInputDialog, "getItem", lambda *args: (args[3][1], True)
    )
    shown = []

    def inspect():
        session = deck.findChildren(Presentation)[-1]

        def audience_color():
            image = session.audience.grab().toImage()
            return image.pixelColor(image.width() // 2, image.height() // 2).name()

        try:
            shown.append(
                (
                    session.stage.isFullScreen(),
                    bool(session.stage.findChildren(QPlainTextEdit)),
                    session.stage.screen().name(),
                    session.screen().name(),
                    session.notes.toPlainText(),
                    session.next_slide.slide,
                    audience_color(),
                )
            )
            session.stage.activateWindow()
            QTest.qWaitForWindowActive(session.stage, 500)
            QTest.keyClick(session.stage, Qt.Key_B)
            QTest.keyClick(session.stage, Qt.Key_PageDown)
            shown.append((session.notes.toPlainText(), audience_color()))
            session.activateWindow()
            QTest.qWaitForWindowActive(session, 500)
            QTest.keyClick(session, Qt.Key_B)
            shown.append(audience_color())
        finally:
            session.reject()

    QTimer.singleShot(120, inspect)
    deck.commands["Present from start"].trigger()
    assert shown == [
        (
            True,
            False,
            screens[1].name(),
            screens[0].name(),
            "Private opening",
            deck.slides[2],
            "#244c70",
        ),
        ("Private closing", "#000000"),
        "#358360",
    ]


def test_fullscreen_ink_is_temporary(deck, monkeypatch):
    monkeypatch.setattr(QInputDialog, "getItem", lambda *args: (args[3][0], True))
    shown = []

    def inspect():
        session = deck.findChildren(Presentation)[-1]
        slide = session.audience
        try:
            session.activateWindow()
            QTest.qWaitForWindowActive(session, 500)
            shown.append(slide.cursor().shape())
            center = slide.slide_rect().center().toPoint()
            for key, offset in [(Qt.Key_P, -36), (Qt.Key_H, 36)]:
                QTest.keyClick(session, key)
                start = QPoint(center.x() - 40, center.y() + offset)
                end = QPoint(center.x() + 40, center.y() + offset)
                QTest.mousePress(slide, Qt.LeftButton, pos=start)
                QTest.mouseMove(slide, pos=end)
                QTest.mouseRelease(slide, Qt.LeftButton, pos=end)
                image = slide.grab().toImage()
                scale = image.devicePixelRatio()
                shown.append(
                    image.pixelColor(round(center.x() * scale), round(start.y() * scale)).name()
                )
            QTest.keyClick(session, Qt.Key_Right)
            assert not session.marks.get(deck.slides[2]["id"])
            QTest.keyClick(session, Qt.Key_Left)
            shown.append([mark["tool"] for mark in session.marks[deck.slides[0]["id"]]])
            QTest.keyClick(session, Qt.Key_E)
            QTest.keyClick(session, Qt.Key_A)
            shown.append((not session.marks, slide.cursor().shape()))
        finally:
            session.reject()

    QTimer.singleShot(80, inspect)
    deck.commands["Present"].trigger()
    assert shown[0] == Qt.ArrowCursor
    assert shown[1] == "#e63b52"
    assert shown[2] not in ("#244c70", "#ffe65c")
    assert shown[3:] == [["Pen", "Highlighter"], (True, Qt.ArrowCursor)]
    assert not any(slide["layers"] for slide in deck.slides) and not deck.dirty


def test_fullscreen_pointer_menu_and_tablet_ink(deck, qtbot):
    session = Presentation(deck, deck.slides, 0, deck.screen())
    qtbot.addWidget(session)
    session.prepare_audience()
    session.show()
    qtbot.waitExposed(session)
    surface = session.audience
    button = surface.tools_button
    assert button.isVisible() and surface.cursor().shape() == Qt.ArrowCursor
    actions = {action.text().split("\t")[0]: action for action in button.menu().actions()}
    center = surface.slide_rect().center()
    stylus = QPointingDevice.primaryPointingDevice()

    def send(kind, pos, pressure, button, buttons, device=stylus):
        event = QTabletEvent(
            kind, device, pos, surface.mapToGlobal(pos), pressure,
            0, 0, 0, 0, 0, Qt.NoModifier, button, buttons,
        )
        QCoreApplication.sendEvent(surface, event)
        assert event.isAccepted()

    actions["Pen width"].menu().actions()[-1].trigger()
    actions["Pen color"].menu().actions()[1].trigger()
    assert session.pointer_tool == "Pen"
    for name, offset in [("Pen", -30), ("Highlighter", 30)]:
        actions[name].trigger()
        start = center + QPointF(-20, offset)
        end = center + QPointF(20, offset)
        send(QEvent.TabletPress, start, 0.2, Qt.LeftButton, Qt.LeftButton)
        send(QEvent.TabletMove, end, 0.8, Qt.NoButton, Qt.LeftButton)
        send(QEvent.TabletRelease, end, 0, Qt.LeftButton, Qt.NoButton)
    pen, highlighter = session.marks[deck.slides[0]["id"]]
    assert pen["pressure"] == pytest.approx([0.2, 0.8])
    assert pen["stroke"] == 20 and pen["color"] == "#2652d9"
    assert len(pen["points"]) == len(highlighter["points"]) == 2
    assert highlighter["tool"] == "Highlighter" and "pressure" not in highlighter

    actions["Laser"].trigger()
    send(QEvent.TabletMove, center, 0, Qt.NoButton, Qt.NoButton)
    assert session.laser_point == QPointF(960, 540)
    image = surface.grab().toImage()
    assert image.pixelColor(round(center.x()), round(center.y())).name() == "#ed2339"
    assert len(session.marks[deck.slides[0]["id"]]) == 2

    # A drag can cross the ink between input events without touching the other stroke.
    session.activateWindow()
    QTest.qWaitForWindowActive(session, 500)
    QTest.keyClick(session, Qt.Key_R)
    assert session.pointer_tool == "Eraser"
    QTest.mousePress(surface, Qt.LeftButton, pos=(center + QPointF(-65, -30)).toPoint())
    QTest.mouseRelease(surface, Qt.LeftButton, pos=(center + QPointF(65, -30)).toPoint())
    assert session.marks[deck.slides[0]["id"]] == [highlighter]

    # An inverted tablet pen erases temporarily without changing the selected tool.
    eraser = QPointingDevice(
        "Test stylus eraser", 1000, QInputDevice.DeviceType.Stylus,
        QPointingDevice.PointerType.Eraser,
        QInputDevice.Capability.Position | QInputDevice.Capability.Pressure,
        1, 1,
    )
    actions["Pen"].trigger()
    point = center + QPointF(0, 30)
    send(QEvent.TabletPress, point, 0.4, Qt.LeftButton, Qt.LeftButton, eraser)
    send(QEvent.TabletRelease, point, 0, Qt.LeftButton, Qt.NoButton, eraser)
    assert not session.marks and session.pointer_tool == "Pen"
    actions["Laser"].trigger()
    send(QEvent.TabletMove, center, 0, Qt.NoButton, Qt.NoButton)
    session.advance(1)
    assert session.laser_point is None
    session.set_blanked(True)
    assert not button.isVisible()
    assert not any(slide["layers"] for slide in deck.slides)
