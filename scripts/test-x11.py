"""Run only under CI's isolated Xvfb display. No recording is retained."""

import os
import sys
import subprocess
import tempfile
from pathlib import Path

from PySide6.QtTest import QTest

from slidestudio import capture, media, x11
from slidestudio.studio import QApplication, Studio

if os.getenv("SLIDESTUDIO_TEST_XVFB") != "1" or not x11.native():
    raise SystemExit("Requires an isolated Xvfb server.")
x11.configure(["--x11"])
app = QApplication([])
w = Studio()
w.confirm = lambda: True
w.show()
assert app.platformName() == "xcb" and QTest.qWaitForWindowExposed(w, 5000)
args = next(iter(x11.sources(w)["Screen"].values()))
x11.probe(args)
with tempfile.TemporaryDirectory() as tmp:
    take = capture.Session(Path(tmp))
    take.start("Screen", args)
    try:
        QTest.qWait(950)
        w.ribbon.setCurrentIndex(1)
        QTest.qWait(950)
    finally:
        take.stop()
    _, proc, path, _ = take.jobs[0]
    assert proc.wait(timeout=20) == 0, path.with_suffix(".log").read_text()
    meta = media.probe(path)
    assert meta["width"] == 1600 and meta["height"] == 900 and meta["frames"] >= 5, meta
    subprocess.run(
        ["ffmpeg", "-v", "error", "-xerror", "-i", str(path), "-f", "null", "-"],
        check=True,
    )
    print("X11 screen capture and full decode passed", meta["frames"])
w.close()

# Run the narrated click sequence in a fresh process with a bounded wait.

with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(
        [sys.executable, "tests/test_tab_switch.py", tmp],
        env={
            **os.environ,
            "QT_QPA_PLATFORM": "xcb",
            "XDG_CONFIG_HOME": tmp + "/cfg",
            "XDG_STATE_HOME": tmp + "/state",
        },
        check=True,
        timeout=60,
    )
    print("X11 narrated new-tab regression passed")
