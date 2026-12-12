import json
from PySide6.QtCore import Qt
from slidestudio.studio import Studio
from slidestudio import persistence as db
from slidestudio.domain import project
from slidestudio.queue_ui import queue


def test_verified_checkpoint(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    data = project()
    for title in ["One", "Two"]:
        data["slides"][0]["title"] = title
        db.checkpoint(tmp_path, data)
    path = tmp_path / "recovery/latest.json"
    path.write_text(path.read_text().replace("Two", "Bad"))
    assert db.recoverable(tmp_path)[1]["slides"][0]["title"] == "One"


def test_order(qtbot, tmp_path):
    w = Studio()
    qtbot.addWidget(w)
    errors = []
    w.error = errors.append
    w.s["frames"] = 12
    q = queue(w)
    q.pause.click()
    for key in "abbc":
        q.add(w.data, tmp_path / (key + ".mp4"), 360)
    assert errors and len(q.waiting) == 3
    q.cancel()
    assert not w.close()
    q.pause.click()
    assert q.active[1].name == "a.mp4"
    w.s["frames"] = 999
    assert q.waiting[0][2]["slides"][0]["frames"] == 12
    qtbot.waitUntil(lambda: not q.jobs(), timeout=30000)
    assert sorted(p.name for p in tmp_path.glob("*.mp4")) == ["a.mp4", "b.mp4"]
    q.clear()
    assert q.tree.topLevelItemCount() == 0


def test_keyboard(qtbot):
    w = Studio()
    qtbot.addWidget(w)
    w.show()
    w.activateWindow()
    w.tracks.setFocus()
    qtbot.waitUntil(w.tracks.hasFocus)
    qtbot.keyClick(w.tracks, Qt.Key_End)
    assert w.t == w.s["frames"] - 1
    qtbot.keyClick(w.tracks, Qt.Key_BracketLeft)
    assert w.t == w.s["frames"] - 2
    qtbot.keyClick(w.tracks, Qt.Key_Home)
    assert w.t == 0
    qtbot.keyClick(w.tracks, Qt.Key_E, Qt.ControlModifier | Qt.ShiftModifier)
    assert queue(w).isVisible()


def test_failed_destination_does_not_stop_queue(qtbot, tmp_path):
    w = Studio()
    qtbot.addWidget(w)
    w.s["frames"] = 10
    q = queue(w)
    q.pause.click()
    first = tmp_path / "occupied.mp4"
    second = tmp_path / "ok.mp4"
    q.add(w.data, first, 360)
    q.add(w.data, second, 360)
    first.write_bytes(b"existing")
    q.pause.click()
    qtbot.waitUntil(lambda: not q.jobs(), timeout=20000)
    assert first.read_bytes() == b"existing"
    assert second.stat().st_size > 0
    assert q.tree.topLevelItem(1).text(2) == "Completed"


def test_history_budget(qtbot, monkeypatch):
    w = Studio()
    qtbot.addWidget(w)
    monkeypatch.setattr(w, "snapshot", lambda: ({}, 0))
    w.data["slides"] = [dict(layers=[{}] * 175) for _ in range(100)]
    for _ in range(8):
        w.before()
    assert len(w.undo_stack) == 2
    w.dirty = False


def test_delayed_capture_start(monkeypatch, tmp_path):
    from slidestudio import capture
    from types import SimpleNamespace

    clock = iter([10, 10.2, 10.3])
    monkeypatch.setattr(capture, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    monkeypatch.setattr(capture.subprocess, "Popen", lambda *a, **kw: object())
    session = capture.Session(tmp_path)
    session.start("Screen", [])
    session.start("Camera", [])
    assert [job[3] for job in session.jobs] == [0, 3]
