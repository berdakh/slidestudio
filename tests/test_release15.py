import json

import pytest
from PySide6.QtCore import Qt
from slidestudio.studio import Studio
from slidestudio import persistence as db
from slidestudio.domain import project
from slidestudio.platform_support import LINUX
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


@pytest.mark.skipif(not LINUX, reason="Active encoder pause uses Linux process signals")
def test_export_pause_resume_timing_and_close_notice(qtbot, tmp_path, monkeypatch):
    import sys
    from pathlib import Path
    from threading import Event

    from PySide6.QtGui import QCloseEvent
    from PySide6.QtWidgets import QApplication, QMessageBox
    from slidestudio import export

    w = Studio()
    qtbot.addWidget(w)
    w.show()
    q = queue(w)
    child_started = Event()
    allow_encoder_to_finish = tmp_path / "continue"
    notices = []

    def fake_export(data, root, path, height, progress, control, mode, status):
        status("CPU")
        # A live child process gives the pause test the same signal path as FFmpeg.
        script = (
            "from pathlib import Path; from time import sleep; from sys import argv\n"
            "while not Path(argv[1]).exists(): sleep(0.01)"
        )
        with export.encoder_process([sys.executable, "-c", script, str(allow_encoder_to_finish)], control) as child:
            try:
                progress(30)
                child_started.set()
                while child.poll() is None:
                    if control():
                        raise RuntimeError("Cancelled")
                    try:
                        child.wait(timeout=0.05)
                    except export.subprocess.TimeoutExpired:
                        pass
                if control():
                    raise RuntimeError("Cancelled")
                progress(90)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()

    def notice(dialog):
        notices.append((dialog.windowTitle(), dialog.text()))
        next(b for b in dialog.buttons() if b.text() == "Open export queue").click()
        return dialog.result()

    monkeypatch.setattr(export, "export", fake_export)
    monkeypatch.setattr(QMessageBox, "exec", notice)
    q.add(w.data, tmp_path / "audio.mp4", 360)
    qtbot.waitUntil(child_started.is_set, timeout=5000)
    qtbot.waitUntil(lambda: q.bar.value() == 30)
    try:
        q.samples = ((1000, 30), (4000, 90))
        q.update_timing()
        assert "About 00:10 remaining" in q.timing.text()
        q.pause_current.click()
        assert q.pause_current.text() == "Resume export"
        assert q.pause_started is not None
        assert "Export paused" in q.bar.text()
        assert "remaining" not in q.timing.text()

        close = QCloseEvent()
        QApplication.sendEvent(w.windowHandle(), close)
        assert not close.isAccepted() and q.isVisible()
        assert notices and "paused" in notices[0][1]

        child = w.job.control.process
        def child_paused():
            return any(
                line.startswith("State:") and "(stopped)" in line
                for line in (Path("/proc") / str(child.pid) / "status").read_text().splitlines()
            )
        qtbot.waitUntil(child_paused)
        q.pause_current.click()
        assert q.pause_current.text() == "Pause export"
        qtbot.waitUntil(lambda: not child_paused())

        q.pause_current.click()
        qtbot.waitUntil(child_paused)
        q.interrupt()
        allow_encoder_to_finish.touch()
        qtbot.waitUntil(lambda: not q.jobs(), timeout=5000)
        assert q.tree.topLevelItem(0).text(2) == "Cancelled"
        assert child.poll() is not None and not q.timer.isActive()
    finally:
        if q.jobs():
            q.interrupt()
            allow_encoder_to_finish.touch()
            qtbot.waitUntil(lambda: not q.jobs(), timeout=5000)


@pytest.mark.parametrize("close_tab", [False, True])
def test_cancel_export_and_close(qtbot, tmp_path, monkeypatch, close_tab):
    from threading import Event

    from PySide6.QtGui import QCloseEvent
    from PySide6.QtWidgets import QApplication, QMessageBox
    from slidestudio import documents, export

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    qtbot.addWidget(w)
    w.show()
    q = queue(w)
    cancelled = Event()
    finish = Event()
    started = []
    save_checks = []

    def fake_export(data, root, path, height, progress, control, mode, status):
        started.append(path.name)
        while not control():
            cancelled.wait(0.01)
        cancelled.set()
        if not finish.wait(5):
            raise RuntimeError("Test encoder did not finish")
        raise RuntimeError("Cancelled")

    def choose(dialog):
        assert dialog.defaultButton().text() == "Keep open"
        next(b for b in dialog.buttons() if b.text() == "Cancel export and close").click()
        return dialog.result()

    def confirm():
        save_checks.append((getattr(w, "job", None), len(q.waiting)))
        return True

    monkeypatch.setattr(export, "export", fake_export)
    monkeypatch.setattr(QMessageBox, "exec", choose)
    w.confirm = confirm
    w.dirty = True
    q.pause.setChecked(close_tab)
    q.add(w.data, tmp_path / "first.mp4", 360)
    q.add(w.data, tmp_path / "second.mp4", 360)
    try:
        if close_tab:
            documents.close(w, 0)
        else:
            qtbot.waitUntil(lambda: started == ["first.mp4"])
            q.show()
            close_queue = QCloseEvent()
            QApplication.sendEvent(q.windowHandle(), close_queue)
            assert close_queue.isAccepted() and not q.isVisible()
            assert q.active is not None and not cancelled.is_set()

            close = QCloseEvent()
            QApplication.sendEvent(w.windowHandle(), close)
            assert not close.isAccepted()
            qtbot.waitUntil(cancelled.is_set)
            assert w.job is not None
        assert w.isVisible() and not q.waiting and not save_checks
        finish.set()
        if close_tab:
            qtbot.waitUntil(lambda: w.empty_page is not None)
            assert w.isVisible() and not started
        else:
            qtbot.waitUntil(lambda: not w.isVisible())
            assert started == ["first.mp4"]
        assert save_checks == [(None, 0)]
        assert [q.tree.topLevelItem(i).text(2) for i in range(2)] == ["Cancelled", "Cancelled"]
        assert not list(tmp_path.glob("*.mp4"))
    finally:
        finish.set()
        if q.active:
            q.interrupt()
            qtbot.waitUntil(lambda: not q.active, timeout=5000)
