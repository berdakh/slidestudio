import pytest
from PySide6.QtCore import QTimer, Qt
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
    monkeypatch.setattr(
        QInputDialog, "getItem", lambda *args: (args[3][-1], True)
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
        (True, False, screens[-1].name(), "Private opening", deck.slides[2], "#244c70"),
        ("Private closing", "#000000"),
        "#358360",
    ]
