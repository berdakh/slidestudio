"""Opt-in Linux integration for PRs 22/23; real exporter, encoder and dialogs.

Only encoder_process is observed: its original context manager launches real
FFmpeg with test-only -re on rawvideo input. This bounds the opportunity
to operate the UI on fast CPUs without substituting either exporter or child.
"""

from contextlib import contextmanager
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time
from types import SimpleNamespace
import wave

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from slidestudio import documents, export, persistence as db
from slidestudio.domain import layer, project, slide
from slidestudio.queue_ui import queue
from slidestudio.studio import Studio

pytestmark = pytest.mark.skipif(
    os.getenv("SLIDESTUDIO_TEST_FFMPEG") != "1" or not sys.platform.startswith("linux"),
    reason="Opt in with scripts/test-ffmpeg-export.sh on Linux",
)


def stopped(process):
    try:
        state = (Path("/proc") / str(process.pid) / "status").read_text()
    except FileNotFoundError:
        return False
    return any(line.startswith("State:") and "(stopped)" in line for line in state.splitlines())


def digest_tree(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


@pytest.fixture
def live(qtbot, tmp_path, monkeypatch):
    # Set before constructing Studio: no real drafts, settings or recents opened.
    for kind in ("CONFIG", "STATE", "DATA", "CACHE"):
        monkeypatch.setenv(f"XDG_{kind}_HOME", str(tmp_path / kind.lower()))
    for tool in ("ffmpeg", "ffprobe"):
        assert shutil.which(tool), f"Required integration prerequisite missing: {tool}"
    encoders = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"],
                              capture_output=True, text=True, check=True, timeout=10)
    assert "libx264" in encoders.stdout, "Integration requires the CPU libx264 encoder"
    source = tmp_path / "source"
    db.prepare(source)
    audio = source / "assets" / "tone.wav"
    with wave.open(str(audio), "wb") as f:
        f.setparams((1, 2, 48000, 0, "NONE", "NONE"))
        f.writeframes(b"".join(struct.pack("<h", round(8000 * math.sin(2 * math.pi * 440 * i / 48000)))
                               for i in range(48000 * 6)))
    data = project()
    data["title"] = "Disposable FFmpeg integration"
    data["assets"] = {"tone": dict(path="assets/tone.wav", audio=True, video=False,
                                   frames=180, sha256=hashlib.sha256(audio.read_bytes()).hexdigest())}
    data["slides"] = []
    for color in ("#ff0000", "#0000ff"):
        s = dict(slide(), frames=90, bg=color)
        # A one-frame reveal forces stride=1, exercising raw frame writes at 30fps.
        s["layers"] = [dict(layer("Rectangle"), start=1, length=89, x=500, y=500, w=100, h=100),
                       dict(layer("Audio"), asset="tone", length=90)]
        data["slides"].append(s)
    db.write(source / "manifest.json", data)
    original_source = digest_tree(source)
    output = tmp_path / "output"
    output.mkdir()
    preserved = output / "existing.mp4"
    preserved.write_bytes(b"Pre-existing output must never be overwritten or removed")
    before = digest_tree(output)
    w = Studio()
    # Own teardown here: pytest-qt closes registered widgets before fixture
    # finalizers, which would open the disposable project's unsaved dialog.
    w.reset(data, source, False)
    w.encoder = "cpu"
    w.dirty = True
    w.show()
    q = queue(w)
    processes, commands = [], []
    original_encoder = export.encoder_process

    @contextmanager
    def observed_encoder(args, control, **kwargs):
        args = list(args)
        # Input throttling only; libx264, audio filters, MP4 muxing and production
        # ExportControl.watch/SIGSTOP/SIGCONT/kill/wait all remain in use.
        if "rawvideo" in args and ctx.pace:
            index = args.index("-i")
            args[index:index] = ["-re"]
        with original_encoder(args, control, **kwargs) as process:
            commands.append(args)
            processes.append(process)
            yield process

    monkeypatch.setattr(export, "encoder_process", observed_encoder)
    ctx = SimpleNamespace(w=w, q=q, output=output, data=data, processes=processes,
                          commands=commands, qtbot=qtbot, pace=True)
    try:
        yield ctx
    finally:
        # Cancel through production control first, even if a test fails while paused.
        w.dirty = False
        if q.active:
            q.interrupt()
        for row, *_ in q.waiting:
            row.setText(2, "Cancelled")
        q.waiting.clear()
        qtbot.waitUntil(lambda: not q.active, timeout=15000)
        for p in processes:
            assert p.poll() is not None, f"Leaked FFmpeg PID {p.pid}"
            assert not (Path("/proc") / str(p.pid)).exists(), f"Unreaped FFmpeg PID {p.pid}"
        w.dirty = False
        w.close()
        w.deleteLater()
        assert digest_tree(source) == original_source, "Source fixture changed"
        assert all(digest_tree(output).get(k) == v for k, v in before.items()), "Existing output changed"


def start(ctx, separate=False):
    out = ctx.output / ("slides" if separate else "render.mp4")
    if separate:
        out.mkdir()
    ctx.q.add(ctx.data, out, 360)
    ctx.qtbot.waitUntil(lambda: bool(ctx.processes), timeout=10000)
    p = ctx.processes[-1]
    assert Path(f"/proc/{p.pid}/exe").resolve() == Path(shutil.which("ffmpeg")).resolve()
    assert ctx.w.job.mode == "cpu"
    command = ctx.commands[-1]
    assert command[command.index("-c:v") + 1] == "libx264"
    assert not any(x in command for x in ("-hwaccel", "-vaapi_device", "-qsv_device"))
    ctx.qtbot.waitUntil(lambda: ctx.q.frame_count >= 5, timeout=10000)
    assert p.poll() is None, ctx.w.job.error
    return out, p


def pause(ctx, p):
    ctx.qtbot.waitUntil(lambda: bool(list(ctx.output.rglob("result.mp4"))), timeout=5000)
    ctx.q.pause_current.click()
    ctx.qtbot.waitUntil(lambda: stopped(p), timeout=5000)
    assert ctx.q.pause_started is not None
    assert ctx.q.pause_current.text() == "Resume export"
    assert "Export paused" in ctx.q.bar.text()
    # A file exists inside the production temporary directory: cleanup assertions
    # later cannot pass merely because no real encoding ever started.
    ctx.qtbot.waitUntil(lambda: bool(list(ctx.output.rglob("result.mp4"))), timeout=5000)


def assert_clean(ctx, completed=()):
    expected = {"existing.mp4", *completed}
    assert {p.name for p in ctx.output.iterdir()} == expected
    assert not ctx.q.jobs() and getattr(ctx.w, "job", None) is None
    assert not ctx.q.timer.isActive()
    assert all(p.poll() is not None for p in ctx.processes)


def probe_integrity(path, frames=180):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-count_frames", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True, text=True, timeout=30, check=True,
    )
    assert not result.stderr
    info = json.loads(result.stdout)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert video["codec_name"] == "h264" and video["pix_fmt"] == "yuv420p"
    assert (video["width"], video["height"]) == (640, 360)
    assert Fraction(video["avg_frame_rate"]) == 30
    assert int(video["nb_read_frames"]) == frames
    assert audio["codec_name"] == "aac" and int(audio["sample_rate"]) == 48000
    for duration in (video["duration"], audio["duration"], info["format"]["duration"]):
        assert abs(float(duration) - frames / 30) <= 1 / 30
    # ffprobe metadata alone does not establish that the whole file decodes.
    decoded = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(path),
                              "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"],
                             capture_output=True, timeout=30, check=True)
    assert not decoded.stderr
    # Sample both sides of the slide boundary independently of SlideStudio's decoder.
    for second, channel in ((1, 0), (4, 2)):
        pixel = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(second), "-i", str(path),
                                "-frames:v", "1", "-vf", "crop=2:2:20:20,format=rgb24", "-f", "rawvideo", "-"],
                               capture_output=True, timeout=15, check=True).stdout
        assert pixel[channel] > 230 and pixel[2 - channel] < 25
    samples = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1",
                              "-ar", "48000", "-f", "s16le", "-"],
                             capture_output=True, timeout=15, check=True).stdout
    assert abs(len(samples) / 2 / 48000 - frames / 30) < 0.06
    values = struct.unpack(f"<{len(samples) // 2}h", samples)
    assert math.sqrt(sum(v * v for v in values) / len(values)) > 1000


@pytest.mark.parametrize("hide", ["button", "window_x"])
def test_real_mp4_pause_timing_hide_resume_and_integrity(live, hide):
    c, q = live, live.q
    out, p = start(c)
    statuses, progress = [], []
    c.w.job.status.connect(statuses.append)
    c.w.job.progress.connect(progress.append)
    c.qtbot.waitUntil(lambda: q.samples is not None and q.samples[1][0] - q.samples[0][0] >= 1100, timeout=10000)
    q.update_timing()
    assert "remaining" in q.timing.text()
    def hide_queue():
        q.show()
        if hide == "button":
            next(b for b in q.findChildren(QPushButton) if b.text() == "Hide").click()
        else:
            event = QCloseEvent()
            QApplication.sendEvent(q.windowHandle(), event)
            assert event.isAccepted()
        assert not q.isVisible() and c.w.isVisible()

    hide_queue()
    hidden_frame = q.frame_count
    c.qtbot.waitUntil(lambda: q.frame_count > hidden_frame, timeout=5000)
    assert not q.isVisible() and p.poll() is None and not stopped(p)
    q.open_queue.click()
    pause(c, p)
    frozen, wall = q.active_ms(), time.monotonic()
    c.qtbot.wait(1200)
    assert q.active_ms() == frozen
    assert q.clock.elapsed() - q.pause_started >= 1100
    q.update_timing()
    assert "remaining" not in q.timing.text()
    q.pause.setChecked(True)  # Separate next-job queue pause must not resume the encoder.
    next_path = c.output / "waiting.mp4"
    q.add(c.data, next_path, 360)
    assert len(q.waiting) == 1 and stopped(p)
    hide_queue()
    assert stopped(p)
    assert not c.w.can_close_document()
    q.open_queue.click()
    assert q.isVisible()
    q.pause_current.click()
    c.qtbot.waitUntil(lambda: not stopped(p), timeout=5000)
    assert q.pause_started is None and q.paused_ms >= (time.monotonic() - wall) * 1000 - 150
    c.qtbot.waitUntil(lambda: q.active_ms() >= frozen + 300, timeout=5000)
    c.qtbot.waitUntil(lambda: q.active is None, timeout=20000)
    row = q.tree.topLevelItem(0)
    assert row.text(2) == "Completed"
    displayed_seconds = sum(int(v) * 60 ** i for i, v in enumerate(reversed(row.text(3).split(":"))))
    # UI text has whole-second precision; do not race the next second boundary.
    assert abs(displayed_seconds - (q.clock.elapsed() - q.paused_ms) / 1000) < 1.2
    assert "Finalizing MP4" in statuses and progress[-1] == 180
    assert all(n < 180 for n in progress[:-1])
    assert len(q.waiting) == 1 and len(c.processes) == 1 and not next_path.exists()
    q.tree.setCurrentItem(q.waiting[0][0])
    q.cancel()
    assert_clean(c, [out.name])
    probe_integrity(out)


@pytest.mark.parametrize("separate", [False, True])
def test_cancel_selected_while_real_ffmpeg_is_paused(live, separate):
    c = live
    out, p = start(c, separate)
    if separate:
        c.qtbot.waitUntil(lambda: len(c.processes) == 2, timeout=10000)
        assert list(out.rglob("Slide-001.mp4")), "First slide never finished"
        p = c.processes[-1]
    pause(c, p)
    c.q.tree.setCurrentItem(c.q.active[0])
    c.q.cancel()
    c.qtbot.waitUntil(lambda: not c.q.jobs(), timeout=10000)
    assert c.q.tree.topLevelItem(0).text(2) == "Cancelled"
    assert p.poll() is not None
    if separate:
        assert out.is_dir() and not list(out.iterdir())
        out.rmdir()
    else:
        assert not out.exists()
    assert_clean(c)


@contextmanager
def dialog_choices(ctx, choice):
    """Click actual modal buttons; do not replace QMessageBox.exec or confirm."""
    seen, save_checks = [], []
    timer = QTimer()
    timer.setInterval(10)

    def answer():
        dialog = QApplication.activeModalWidget()
        if not isinstance(dialog, QMessageBox) or dialog.property("integration_answered"):
            return
        dialog.setProperty("integration_answered", True)
        seen.append(dialog.windowTitle())
        if dialog.windowTitle() == "MP4 export in progress":
            assert dialog.defaultButton().text() == "Keep open"
            assert dialog.escapeButton().text() == "Keep open"
            button = next(b for b in dialog.buttons() if b.text() == choice)
            QTimer.singleShot(0, lambda: button.click())
        elif dialog.windowTitle() == "Unsaved changes":
            save_checks.append((getattr(ctx.w, "job", None), len(ctx.q.waiting),
                                all(p.poll() is not None for p in ctx.processes)))
            dialog.button(QMessageBox.Discard).click()
        else:
            pytest.fail(f"Unexpected modal: {dialog.windowTitle()}")

    timer.timeout.connect(answer)
    timer.start()
    try:
        yield seen, save_checks
    finally:
        timer.stop()


def close_editor(ctx, close_tab):
    if close_tab:
        documents.close(ctx.w, 0)
    else:
        event = QCloseEvent()
        QApplication.sendEvent(ctx.w.windowHandle(), event)
        assert not event.isAccepted()  # Deferred until the live job exits.


@pytest.mark.parametrize("close_tab", [False, True], ids=["window", "tab"])
@pytest.mark.parametrize("state", ["running", "paused", "waiting"])
def test_real_export_cancel_and_close_waits_for_cleanup(live, close_tab, state):
    c, q = live, live.q
    if state == "waiting":
        q.pause.setChecked(True)
        q.add(c.data, c.output / "never-started.mp4", 360)
    else:
        _, p = start(c)
        if state == "paused":
            pause(c, p)
    q.add(c.data, c.output / "second.mp4", 360)
    with dialog_choices(c, "Cancel export and close") as (seen, checks):
        close_editor(c, close_tab)
        c.qtbot.waitUntil(lambda: c.w.empty_page is not None if close_tab else not c.w.isVisible(), timeout=15000)
    assert len(seen) == 2
    assert checks == [(None, 0, True)]  # Real save prompt ran only after FFmpeg was reaped.
    assert all(q.tree.topLevelItem(i).text(2) == "Cancelled" for i in range(2))
    assert len(c.processes) == (0 if state == "waiting" else 1)
    assert_clean(c)


@pytest.mark.parametrize("choice", ["Keep open", "Open export queue"])
def test_close_warning_keeps_paused_real_encoder_alive(live, choice):
    c = live
    _, p = start(c)
    pause(c, p)
    c.q.hide()
    with dialog_choices(c, choice) as (seen, checks):
        close_editor(c, False)
    assert len(seen) == 1 and not checks
    assert c.w.isVisible() and c.q.active and stopped(p)
    assert c.q.isVisible() == (choice == "Open export queue")
    c.q.interrupt()
    c.qtbot.waitUntil(lambda: not c.q.jobs(), timeout=10000)
    assert_clean(c)


def test_unpaced_production_cpu_mp4(live):
    c = live
    c.pace = False
    out = c.output / "unpaced.mp4"
    c.q.add(c.data, out, 360)
    c.qtbot.waitUntil(lambda: not c.q.jobs(), timeout=20000)
    assert c.q.tree.topLevelItem(0).text(2) == "Completed"
    assert len(c.commands) == 1 and "-re" not in c.commands[0]
    assert c.commands[0][c.commands[0].index("-c:v") + 1] == "libx264"
    assert_clean(c, [out.name])
    probe_integrity(out)
