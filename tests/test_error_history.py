import os
import subprocess
import sys

from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from slidestudio import capture
from slidestudio import diagnostic_log as log
from slidestudio.log_viewer import LogViewer
from slidestudio.studio import Studio


def test_runtime_hooks_and_rollover(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    log.folder().mkdir(parents=True)
    (log.folder() / "native-crash.log").write_text("private crash path")
    code = """
from slidestudio import diagnostic_log as log
import threading
log.enable()
log.enable()
def fail():
    raise ValueError("secret notes /home/example/lecture")
thread=threading.Thread(target=fail)
thread.start()
thread.join()
fail()
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, timeout=15, check=False
    )
    assert result.returncode == 1
    text = "\n".join(log.history())
    assert text.count("Started SlideStudio") == 1
    assert "Native crash" in text and "Background thread" in text
    assert "Unhandled exception" in text and "ValueError" in text
    assert "secret" not in text and "/home" not in text and "private" not in text
    p = log.folder() / "editor.log"
    assert p.stat().st_mode & 0o077 == 0
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from slidestudio import diagnostic_log as d; d.LIMIT=1024; d.enable(); [d.failure('Export',code=i) for i in range(120)]",
        ],
        check=True,
        timeout=15,
    )
    assert len(list(p.parent.glob("editor.log*"))) == 3
    assert "Exit 119" in log.history()[0]
    assert any("Exit 105" in line for line in log.history())


def test_viewer_and_mic(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    w = Studio()
    qtbot.addWidget(w)
    w.confirm = lambda: True
    log.folder().mkdir(parents=True, exist_ok=True)
    handler = log.LocalHandler(log.folder() / "editor.log")
    import logging

    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
        )
    )
    log.logger.addHandler(handler)
    try:
        monkeypatch.setattr(capture, "devices", lambda *a, **kw: {"Audio": {}})
        w.voice_ranges.mic.button.click()
        monkeypatch.setattr(QMessageBox, "warning", lambda *_: None)
        w.error(PermissionError(13, "permission denied", "/home/private/presentation"))
        log.Heartbeat(0).check(12, True)
        w.commands["Error logs…"].trigger()
        v = w.findChild(LogViewer)
        assert v.isVisible()
        text = v.events.toPlainText()
        assert "No microphone detected" in text and "Access denied" in text
        assert "heartbeat" in text and "private" not in text
        v.level.setCurrentText("Warnings")
        assert (
            "heartbeat" in v.events.toPlainText()
            and "denied" not in v.events.toPlainText()
        )
        v.level.setCurrentText("Errors")
        v.search.setText("MICROPHONE")
        v.copy.click()
        copied = QApplication.clipboard().text()
        assert "Microphone start" in copied and "denied" not in copied
        path = tmp_path / "report.txt"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
        v.save.click()
        assert path.read_text() == copied + "\n"
        log.failure("Microphone test", code=3)
        v.refresh()
        assert v.events.toPlainText().startswith(log.history()[0])
        v.close()
    finally:
        log.logger.removeHandler(handler)
        handler.close()


def test_unavailable_folder(tmp_path):
    file = tmp_path / "unwritable"
    file.write_text("keep")
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from slidestudio import diagnostic_log as d;d.enable();assert not d.available() and d.history()==[]",
        ],
        env=dict(os.environ, XDG_STATE_HOME=str(file)),
        check=True,
        timeout=10,
    )
    assert file.read_text() == "keep"
