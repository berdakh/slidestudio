import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QLabel, QPlainTextEdit

from slidestudio import script_editor, tutorial
from slidestudio.design import Tool
from slidestudio.studio import Studio


@pytest.fixture
def editor(qtbot, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    w = Studio()
    w.confirm = lambda: True
    qtbot.addWidget(w)
    w.show()
    w.activateWindow()
    qtbot.waitUntil(w.isActiveWindow)
    return w


def test_ribbon(editor, qtbot):
    w = editor
    w.top.show()
    w.menu_toggle.setChecked(False)
    w.compact_button.setChecked(False)
    QApplication.processEvents()
    height = w.canvas.height()
    w.ribbon_button.click()
    qtbot.waitUntil(lambda: w.canvas.height() > height)
    assert w.top.isHidden() and not w.ribbon.isVisible() and not w.tools.isVisible()
    assert w.ribbon_button.isVisible() and w.menu_button.isVisible()
    QTest.keyClick(w, Qt.Key_R, Qt.ControlModifier | Qt.ShiftModifier)
    assert w.ribbon.isVisible() and w.tools.isVisible() and w.menuBar().isHidden()
    w.ribbon_button.click()
    other = Studio()
    qtbot.addWidget(other)
    other.show()
    assert other.top.isHidden() and other.ribbon_button.isVisible()
    other.ribbon_button.click()
    assert other.top.isVisible()


def test_guide(editor, qtbot):
    w = editor
    assert all(tutorial.clean(k) in tutorial.HINTS for k in w.commands if k)
    for b in w.findChildren(Tool):
        assert "\n" in b.toolTip() and len(b.toolTip().splitlines()[-1]) > 15, b.text()
    assert "speaker notes" in w.commands["Edit script…"].toolTip()
    assert w.help_menu.toolTipsVisible()
    before = w.snapshot()
    w.commands["Tutorial and command guide"].trigger()
    d = w.findChild(tutorial.Guide)
    assert d.isVisible() and not d.isModal()
    d.next.click()
    assert "Ctrl+Shift+R" in d.page.toPlainText()
    d.search.setText("detach audio")
    assert "soundtrack" in d.page.toPlainText()
    d.search.setText("nonexistentxyz")
    assert not d.next.isEnabled() and "No matches" in d.page.toPlainText()
    d.close()
    assert w.snapshot() == before


@pytest.mark.parametrize("method", ["keyboard", "keypad", "button"])
def test_edit_script(editor, method):
    w = editor
    text = "Reward prediction error\n\n• A new point\n" + "long paragraph " * 140
    result = []

    def apply():
        d = QApplication.activeModalWidget()
        box = d.findChild(QPlainTextEdit)
        box.setPlainText(text)
        d.resize(658, 418)
        result.append(
            (
                box.lineWrapMode(),
                any("words" in label.text() for label in d.findChildren(QLabel)),
            )
        )
        if method == "button":
            d.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok).click()
        elif method == "keypad":
            QTest.keyClick(box, Qt.Key_Enter, Qt.ControlModifier | Qt.KeypadModifier)
        else:
            QTest.keyClick(box, Qt.Key_Return, Qt.ControlModifier)

    QTimer.singleShot(80, apply)
    guard = QTimer(w)
    guard.setSingleShot(True)
    guard.timeout.connect(
        lambda: (
            QApplication.activeModalWidget()
            and QApplication.activeModalWidget().reject()
        )
    )
    guard.start(5000)
    w.commands["Edit script…"].trigger()
    guard.stop()
    assert result == [(QPlainTextEdit.WidgetWidth, True)]
    assert w.s["notes"] == text == w.narrator.script.toPlainText()

    def cancel():
        d = QApplication.activeModalWidget()
        result.append(d.size())
        d.findChild(QPlainTextEdit).clear()
        d.reject()

    QTimer.singleShot(80, cancel)
    assert script_editor.edit(w, "Speaker notes", "Test", text) == (text, False)
    assert result[1].width() == 658 and result[1].height() == 418
    w.history(False)
    assert not w.s.get("notes")
