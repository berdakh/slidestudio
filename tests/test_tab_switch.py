"""Exercise the actual mouse and shortcut paths, including the native player."""

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from slidestudio.studio import Studio


def test_menu_bar(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    qtbot.addWidget(w)
    w.show()
    w.activateWindow()
    qtbot.waitUntil(w.isActiveWindow)
    w.menu_toggle.setChecked(True)
    w.compact_button.setChecked(False)
    w.menu_button.click()
    assert w.menuBar().isHidden() and w.menu_button.isVisible()
    w.change("new")
    QTest.keyClick(w, Qt.Key_Z, Qt.ControlModifier)
    assert len(w.slides) == 1
    w.confirm = lambda: True
    QTest.keyClick(w, Qt.Key_F1, Qt.ControlModifier)
    assert w.tools.isHidden()
    QTest.keyClick(w, Qt.Key_M, Qt.ControlModifier | Qt.ShiftModifier)
    assert w.menuBar().isVisible() and w.tools.isHidden()
    w.menu_button.click()
    other = Studio()
    qtbot.addWidget(other)
    other.show()
    assert other.menuBar().isHidden()
    other.menu_button.click()
    assert other.menuBar().isVisible()
    w.menu_toggle.setChecked(True)
    w.compact_button.setChecked(False)


def test_confirm_closing_last_app_window(tmp_path, qtbot, monkeypatch):
    from PySide6.QtGui import QCloseEvent
    from PySide6.QtWidgets import QApplication, QMessageBox

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    qtbot.addWidget(w)
    w.show()
    responses = iter([QMessageBox.Cancel, QMessageBox.Yes])
    prompts = []

    def question(parent, title, text, buttons, default):
        prompts.append((parent, title, default))
        return next(responses)

    monkeypatch.setattr(QMessageBox, "question", question)
    cancel = QCloseEvent()
    QApplication.sendEvent(w.windowHandle(), cancel)
    assert not cancel.isAccepted() and w.isVisible()

    accept = QCloseEvent()
    QApplication.sendEvent(w.windowHandle(), accept)
    assert accept.isAccepted() and not w.isVisible()
    assert prompts == [(w, "Close SlideStudio", QMessageBox.Cancel)] * 2


def test_narrated_new_tab(tmp_path):
    # A blocked Qt event loop cannot run a pytest-qt timeout callback.
    subprocess.run(
        [sys.executable, __file__, str(tmp_path)],
        env={
            **os.environ,
            "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
            "XDG_STATE_HOME": str(tmp_path / "state"),
        },
        check=True,
        timeout=45,
    )


if __name__ == "__main__":
    import wave

    from PySide6.QtWidgets import QApplication

    from slidestudio import lecture, persistence

    app = QApplication([])
    w = Studio()
    w.show()
    root = Path(sys.argv[1])
    w.confirm = lambda: True
    w.change("new")
    for index in (1, 2):
        w.slides[index - 1]["notes"] = "Narrated slide"
        with wave.open(str(root / f"Voice-{index}.wav"), "wb") as out:
            out.setparams((1, 2, 24000, 0, "NONE", "NONE"))
            out.writeframes(bytes(90 * 48000))
    lecture.apply_voices(w, w.slides, root, "test")
    w.refresh()
    w.nav.setCurrentRow(1)
    w.tracks.setCurrentRow(len(w.layers) - 1)
    w.dirty = True
    QTest.qWait(150)
    for i in range(3):
        w.seek(750)
        w.toggle()
        QTest.qWait(200)
        assert w.players and w.tick.isActive()
        QTest.mouseClick(w.tab_buttons[0], Qt.LeftButton)
        assert not w.tick.isActive() and not w.players
        QTest.qWait(200)
        assert len(w.documents) == 2
        new = w.documents[1]
        assert new.isVisible() and not w.isVisible()
        new.menu_toggle.setChecked(False)
        new.documents_bar.setCurrentIndex(0)
        QTest.qWait(100)
        assert w.isVisible() and w.menuBar().isHidden()
        assert w.dirty and w.i == 1 and w.t >= 750
        assert persistence.recoverable(w.root)[1] == w.data
        new.close()
        QTest.qWait(60)
    w.close()
