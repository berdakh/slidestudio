from datetime import datetime
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QFileDialog

from slidestudio import capture, welcome
from slidestudio import persistence as db
from slidestudio import recording_folders as folders
from slidestudio.studio import Studio


@pytest.fixture
def editor(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(
        folders, "default_parent", lambda: tmp_path / "Documents" / "SlideStudio"
    )
    monkeypatch.setattr(
        QFileDialog,
        "getExistingDirectory",
        lambda *_: pytest.fail("unexpected folder prompt"),
    )
    monkeypatch.setattr(
        capture,
        "devices",
        lambda *a, **kw: {
            "Audio": {"Mic": ["-re", "-f", "lavfi", "-i", "sine=frequency=450"]}
        },
    )
    w = Studio()
    qtbot.addWidget(w)
    w.workspace = QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)
    w.confirm = lambda: True
    w.error = lambda exc: pytest.fail(str(exc))
    w.show()
    yield w
    if w.voice_ranges.mic.session:
        w.voice_ranges.mic.stop(True)
        qtbot.waitUntil(lambda: w.voice_ranges.mic.session is None, timeout=7000)
    w.lanes.tiles.pool.waitForDone()


def test_first_mic_take_and_reuse(editor, qtbot, tmp_path):
    w = editor
    original = w.root
    db.prepare(original)
    (original / "assets" / "draft.txt").write_text("Keep")
    w.layers[0]["text"] = "Draft title"
    w.seek(35)
    mic = w.voice_ranges.mic
    for i in range(2):
        qtbot.mouseClick(mic.button, Qt.LeftButton)
        assert mic.session, w.statusBar().currentMessage()
        assert w.saved and w.root.parent == folders.default_parent()
        if i == 0:
            root = w.root
            assert db.read(root / "manifest.json") == w.data
            assert (root / "assets" / "draft.txt").read_text() == "Keep"
            assert welcome.prefs().value("recent", [], type=list)[0] == str(
                root.resolve()
            )
            w.workspace.setValue(folders.PARENT, str(tmp_path / "other"))
        assert mic.session.folder.parent == root / "recordings"
        qtbot.wait(700)
        qtbot.mouseClick(mic.button, Qt.LeftButton)
        qtbot.waitUntil(lambda: mic.session is None, timeout=6000)
    assert len(w.layers) == 3 and w.layers[1]["start"] == 35
    assert len(list(root.glob("recordings/take-*/Audio.mkv"))) == 2
    assert not (tmp_path / "other").exists()
    assert w.save()
    assert db.read(root / "manifest.json") == w.data


def test_settings_and_manual_cancel(editor, qtbot, monkeypatch, tmp_path):
    w = editor
    d = folders.FolderSettings(w)
    qtbot.addWidget(d)
    assert d.auto.isChecked()
    d.path.setText("relative")
    d.accept()
    assert d.message.text() and not d.result()
    d.auto.setChecked(False)
    d.path.setText(str(folders.default_parent()))
    d.accept()
    assert not folders.FolderSettings(w).auto.isChecked()
    choose = Mock(return_value="")
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", choose)
    w.voice_ranges.mic.button.click()
    choose.assert_called_once()
    assert not w.saved and not w.voice_ranges.mic.session
    assert not list(folders.default_parent().iterdir())
    d = folders.FolderSettings(w)
    qtbot.addWidget(d)
    d.auto.setChecked(True)
    d.path.setText(str(tmp_path / "custom location"))
    d.accept()
    assert folders.ensure_project(w)
    assert w.root.parent == tmp_path / "custom location"
    assert choose.call_count == 1


@pytest.mark.parametrize("voice_only", [True, False])
def test_studio_delayed_creation(editor, qtbot, voice_only):
    w = editor
    opts = {"Camera": {}, "Screen": {}, "System": {}, **capture.devices("")}
    p = capture.Recorder(w, opts, voice_only)
    qtbot.addWidget(p)
    p.show()
    assert not folders.default_parent().exists()
    p.boxes["Audio"].setCurrentIndex(1)
    p.delay.setValue(0)
    p.start()
    try:
        qtbot.waitUntil(lambda: p.state == "recording", timeout=4000)
        assert w.saved and p.session.folder.parent == w.root / "recordings"
        qtbot.wait(650)
        p.finish()
        qtbot.waitUntil(lambda: p.result() == 1, timeout=6000)
    finally:
        if p.session:
            p.session.stop()


def test_collision_and_safe_names(tmp_path, monkeypatch):
    monkeypatch.setattr(folders, "datetime", Mock(now=lambda: datetime(2026, 1, 1)))
    first = folders.allocate(tmp_path, "../Signals / EEG")
    (first / "sentinel").touch()
    second = folders.allocate(tmp_path, "../Signals / EEG")
    assert first.parent == second.parent == tmp_path
    assert first != second and (first / "sentinel").exists()


def test_no_device_and_bad_destination(editor, monkeypatch, tmp_path):
    w = editor
    original = w.root
    with monkeypatch.context() as patch:
        patch.setattr(capture, "devices", lambda *a, **kw: {"Audio": {}})
        w.voice_ranges.mic.button.click()
        assert not folders.default_parent().exists()
    file = tmp_path / "not-a-folder"
    file.write_text("original")
    w.workspace.setValue(folders.PARENT, str(file))
    w.voice_ranges.mic.button.click()
    assert w.root == original and not w.saved and not w.voice_ranges.mic.session
    assert file.read_text() == "original"


def test_save_creates_dated_folder_and_save_as_uses_parent(editor, monkeypatch, tmp_path):
    w = editor
    original = w.root
    db.prepare(original)
    (original / "assets" / "draft.txt").write_text("Keep this asset")
    w.data["title"] = "Audio / Editing"
    monkeypatch.setattr(folders, "datetime", Mock(now=lambda: datetime(2026, 1, 2, 3, 4, 5)))
    assert w.save()
    first = w.root
    assert first == folders.default_parent() / "Audio   Editing - 2026-01-02 03-04-05"
    assert (first / "assets" / "draft.txt").read_text() == "Keep this asset"
    assert db.read(first / "manifest.json") == w.data

    parent = tmp_path / "existing collection"
    parent.mkdir()
    (parent / "leave-alone.txt").touch()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_: str(parent))
    assert w.save(True)
    assert w.root == parent / first.name
    assert (w.root / "assets" / "draft.txt").read_text() == "Keep this asset"
    assert (parent / "leave-alone.txt").exists()
    assert (first / "manifest.json").exists()
