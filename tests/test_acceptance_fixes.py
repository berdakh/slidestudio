"""Fast, offline regressions for the 1.7 acceptance findings."""
from copy import deepcopy
import os
import subprocess
import wave

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QPlainTextEdit

from slidestudio import lecture, persistence as db, script_editor, starter
from slidestudio.studio import Studio


@pytest.fixture
def editor(qtbot, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    w = Studio()
    w.confirm = lambda: True
    w.error = lambda message: pytest.fail(str(message))
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w, timeout=5000)
    starter.open_sample(w)
    assert len(w.slides) == 3 and db.check_assets(w.root, w.data) == 2
    return w


@pytest.mark.parametrize("via", ["button", "keyboard", "cancel"])
def test_script_dialog(editor, qtbot, via):
    w = editor
    initial = w.s["notes"]
    observed = []

    def respond():
        d = QApplication.activeModalWidget()
        try:
            box = d.findChild(QPlainTextEdit)
            area = d.screen().availableGeometry()
            observed.append(
                (d.width(), d.height(), min(700, area.width() - 60),
                 min(350, area.height() - 100), box.toPlainText())
            )
            box.setPlainText("First line\nSecond line")
            if via == "button":
                d.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok).click()
            elif via == "keyboard":
                qtbot.keyClick(box, Qt.Key_Return, Qt.ControlModifier)
            else:
                d.reject()
        except BaseException:
            if d:
                d.reject()
            raise

    QTimer.singleShot(100, respond)
    text, accepted = script_editor.edit(w, "Speaker notes", w.s["title"], initial)
    assert observed
    width, height, min_w, min_h, old_text = observed[0]
    assert width >= min_w and height >= min_h and old_text == initial
    assert accepted == (via != "cancel")
    assert text == ("First line\nSecond line" if accepted else initial)


def test_committed_edit_and_inline_typing_recoverable(editor, qtbot):
    w = editor
    assert w.root in db.pending()
    initial = w.s["notes"]
    w.before()
    w.s["notes"] = "Accepted edit"
    w.redraw()
    assert db.recoverable(w.root)[1]["slides"][0]["notes"] == "Accepted edit"
    w.history(False)
    assert db.recoverable(w.root)[1]["slides"][0]["notes"] == initial
    w.history(True)
    assert db.recoverable(w.root)[1]["slides"][0]["notes"] == "Accepted edit"
    w.narrator.script.setPlainText("Inline")
    w.narrator.script.setPlainText("Inline latest")
    qtbot.waitUntil(
        lambda: db.recoverable(w.root)[1]["slides"][0]["notes"] == "Inline latest",
        timeout=2000,
    )
    # A save/discard/reset must not let a pending idle timer mark another project dirty.
    w.narrator.script.setPlainText("Discarded draft edit")
    orig = w.root
    w.new()
    qtbot.wait(400)
    assert orig not in db.pending() and w.root not in db.pending()


def tone(path):
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, 24000, 24000, "NONE", "not compressed"))
        out.writeframes(b"\x10\0" * 24000)


def source_files(w):
    return {p.name: p.read_bytes() for p in (w.root / "assets").iterdir() if p.is_file()}


@pytest.mark.parametrize("failure", ["missing", "bad-metadata", "publication"])
def test_batch_rollback(editor, tmp_path, monkeypatch, failure):
    w = editor
    before = deepcopy(w.data)
    originals = source_files(w)
    undo = len(w.undo_stack)
    tone(tmp_path / "Voice-1.wav")
    results = None
    if failure != "missing":
        tone(tmp_path / "Voice-2.wav")
    if failure == "bad-metadata":
        results = [{"script": "Missing timing metadata"}] * 2
    if failure == "publication":
        real_link = os.link
        linked = []

        def fail_second(source, dest):
            if linked:
                raise OSError("simulated publication failure")
            real_link(source, dest)
            linked.append(dest)

        monkeypatch.setattr(lecture.os, "link", fail_second)
    expected = {"missing": subprocess.CalledProcessError, "bad-metadata": KeyError, "publication": OSError}[failure]
    with pytest.raises(expected):
        lecture.apply_voices(w, w.slides[:2], tmp_path, "af_heart", results)
    assert w.data == before and source_files(w) == originals
    assert len(w.undo_stack) == undo and not list(w.root.glob(".narration-*"))
    assert db.check_assets(w.root, w.data) == 2


def test_successful_batch_retake_and_recovery(editor, tmp_path):
    w = editor
    source = source_files(w)
    targets = w.slides[:2]
    for voice in ("af_heart", "af_sky"):
        for j in (1, 2):
            tone(tmp_path / f"Voice-{j}.wav")
        lecture.add_voices(w, targets, tmp_path, voice)
        for target in targets:
            clips = [o for o in target["layers"] if o.get("narration")]
            assert len(clips) == 1 and clips[0]["voice"] == voice
            assert clips[0]["length"] == 30
        assert {name: source_files(w)[name] for name in source} == source
        assert db.check_assets(w.root, w.data) == 4
        assert db.recoverable(w.root)[1] == w.data
        assert w.slides[0] is targets[0]


def test_unchanged_checkpoint_repairs_damaged_marker(tmp_path, monkeypatch):
    from slidestudio.domain import project

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    root = db.draft()
    data = project()
    db.checkpoint(root, data)
    latest = root / "recovery/latest.json"
    stamp = latest.stat().st_mtime_ns
    db.checkpoint(root, data)
    assert latest.stat().st_mtime_ns == stamp  # unnecessary rewrite avoided
    db.marker(root).write_bytes(b"\xff\xff")
    db.checkpoint(root, data)
    assert root in db.pending()
    assert db.recoverable(root)[1] == data
