import pytest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from PySide6.QtCore import Qt, QTimer
from slidestudio import persistence as db, export
from slidestudio.studio import Studio
from slidestudio.domain import project
from slidestudio.media import Decoder


@pytest.fixture
def editor(qtbot, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    qtbot.addWidget(w)
    w.confirm = lambda: True
    w.show()
    qtbot.waitExposed(w)
    return w


def test_recover_corrupt_latest(editor):
    w = editor
    w.s["notes"] = "One"
    db.checkpoint(w.root, w.data)
    w.s["notes"] = "Two"
    db.checkpoint(w.root, w.data)
    db.checkpoint(w.root, w.data)
    (w.root / "recovery/latest.json").write_text("incomplete")
    assert w.root in db.pending()
    file, d = db.recoverable(w.root)
    assert file.name == "previous.json" and d["slides"][0]["notes"] == "One"


def test_recover_damaged_manifest(editor, monkeypatch):
    w = editor
    w.s["notes"] = "First saved"
    db.commit(w.root, w.data)
    w.s["notes"] = "Other"
    db.commit(w.root, w.data)
    file = w.root / "manifest.json"
    file.write_text("broken")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(file), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    w.open_project()
    assert w.dirty and w.s["notes"] == "First saved" and file.read_text() == "broken"


def test_shortcuts(editor, qtbot):
    w = editor
    assert not w.windowIcon().isNull()
    w.nav.setFocus()
    qtbot.keyClick(w.nav, Qt.Key_F6)
    assert w.narrator.script.hasFocus()
    assert w.slider.accessibleName()
    called = []

    def close():
        d = QApplication.activeModalWidget()
        if d:
            called.append(d.windowTitle())
            d.reject()

    QTimer.singleShot(80, close)
    qtbot.keyClick(w.narrator.script, Qt.Key_F1)
    qtbot.wait(120)
    assert called and "2.1.0" in called[0]


def test_exact_build_frames(qapp, tmp_path):
    data = project()
    s = data["slides"][0]
    s["frames"] = 60
    s["layers"][0].update(kind="Rectangle", color="#ff0000", start=30, length=30)
    assert export.step(data) == 30
    path = tmp_path / "cue.mp4"
    export.export(data, tmp_path, path, 360)
    dec = Decoder()
    assert dec(path, 29).pixelColor(80, 160).green() > 230
    assert dec(path, 30).pixelColor(80, 160).green() < 20
    dec.clear()
    s["layers"][0]["start"] = 29
    assert export.step(data) == 1


def test_asset_recursion(editor, monkeypatch):
    w = editor
    nested = w.root / "assets" / "nested"
    nested.mkdir(parents=True)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: str(nested))
    errors = []
    w.error = errors.append
    assert not w.save(True)
    assert errors and not list(nested.iterdir())
