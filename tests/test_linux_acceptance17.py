"""SlideStudio 1.7 acceptance tests: use disposable starter projects only.

Run via scripts/test-linux-acceptance.sh, which isolates XDG directories before Qt starts.
The optional live Kokoro case never downloads models.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import wave
from copy import deepcopy

import numpy as np
import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QDialogButtonBox
from slidestudio import ai, lecture, media, models, persistence as db, render, starter
from slidestudio import export as ex
from slidestudio.assistant_ui import run
from slidestudio.production_ui import background
from slidestudio.slide_controls import equation_editor
from slidestudio.studio import Studio

pytestmark = pytest.mark.skipif(
    os.getenv("SLIDESTUDIO_ACCEPTANCE") != "1",
    reason="Opt-in: use scripts/test-linux-acceptance.sh (SLIDESTUDIO_ACCEPTANCE=1)",
)


def asset_hashes(w):
    return {
        a["path"]: hashlib.sha256((w.root / a["path"]).read_bytes()).hexdigest()
        for a in w.data["assets"].values()
    }


@pytest.fixture
def editor(tmp_path, qtbot, monkeypatch):
    # Unique state even within the already isolated runner.
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    errors = []
    w.error = lambda msg: errors.append(str(msg))
    w.confirm = lambda: True
    w.encoder = w.ai_device = "cpu"
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w, timeout=5000)
    if os.getenv("ACCEPTANCE_NATIVE") == "1":
        assert QApplication.platformName() in ("xcb", "wayland", "wayland-egl"), "Native Qt backend required"
    starter.open_sample(w)
    assert not errors, errors
    assert w.data["title"] == "See the sound"
    assert len(w.slides) == 3 and [s["frames"] for s in w.slides] == [150] * 3
    assert db.check_assets(w.root, w.data) == 2
    yield w
    w.stop()
    # Prevent a Qt abort if an assertion fails during background export.
    if getattr(w, "job", None):
        w.exports.pause.setChecked(True)
        w.exports.waiting.clear()
        w.job.requestInterruption()
        qtbot.waitUntil(lambda: w.job is None, timeout=60000)
    if hasattr(w, "exports"):
        w.exports.waiting.clear()
        w.exports.close()
    w.close()
    assert not errors, errors


def pcm(path, rate=48000):
    return np.frombuffer(subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
        "-vn", "-ac", "1", "-ar", str(rate), "-f", "s16le", "pipe:1"
    ], timeout=60), dtype="<i2").astype(np.float64) / 32768


def rms(x):
    assert x.size
    return float(np.sqrt(np.mean(x*x)))


def lag_envelope(actual, expected, start, duration, rate=48000):
    # Compare 10-ms RMS profiles, not sample phase (AAC can change phase).
    hop = rate // 100
    def envelope(x):
        return np.sqrt(np.mean(x[:len(x)//hop*hop].reshape(-1, hop)**2, axis=1))
    x, y = envelope(actual), envelope(expected)
    i, n = round(start*100), round(duration*100)
    target = y[:n]
    candidates = []
    for lag in range(-10, 11):
        a = i+lag
        if a >= 0 and a+n <= len(x):
            segment = x[a:a+n]
            candidates.append((float(np.corrcoef(segment, target)[0, 1]), lag*10))
    score, lag = max(candidates)
    print(f"audio onset {start}s: RMS-envelope corr={score:.4f}; lag={lag} ms")
    assert score >= .90 and abs(lag) <= 67


def rgb(image):
    image = image.convertToFormat(QImage.Format_RGB888)
    assert not image.isNull()
    return np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
        image.height(), image.bytesPerLine())[:, :image.width()*3].astype(np.int16)


def test_starter_save_copy_and_reopen(editor, tmp_path, monkeypatch):
    w = editor
    original_root = w.root
    hashes = asset_hashes(w)
    dest = tmp_path / "disposable saved lecture"
    dest.mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: str(dest))
    assert w.save(copy=True)
    assert w.root == dest and db.read(dest / "manifest.json") == w.data
    assert asset_hashes(w) == hashes and db.check_assets(dest, w.data) == 2
    w.before()
    w.s["notes"] = "Acceptance edit"
    assert w.save()
    assert db.read(db.versions(dest)[0])["slides"][0]["notes"] != "Acceptance edit"
    w.open_path(dest / "manifest.json")
    assert w.s["notes"] == "Acceptance edit" and not w.dirty
    for name, digest in hashes.items():
        assert hashlib.sha256((original_root / name).read_bytes()).hexdigest() == digest


def test_playback_and_cpu_export_responsiveness(editor, qtbot, tmp_path, record_property):
    w = editor
    print("Qt platform:", QApplication.platformName())
    source = asset_hashes(w)
    intervals, ticks = [], []
    start = time.monotonic()
    last = [start]
    monitor = QTimer(w)
    monitor.setTimerType(Qt.PreciseTimer)
    monitor.setInterval(50)
    def pulse():
        now = time.monotonic()
        intervals.append((now-last[0])*1000)
        last[0] = now
        ticks.append(w.t)
    monitor.timeout.connect(pulse)
    monitor.start()
    out = tmp_path / "starter-background.mp4"
    try:
        background(w, w.data, out, 720)
        assert w.job is not None
        w.nav.setCurrentRow(1)  # waveform video with audio
        w.toggle()
        qtbot.waitUntil(lambda: w.t >= 30, timeout=8000)
        assert w.tick.isActive() and w.players
        w.stop()
        assert not w.tick.isActive() and not w.players
        for row in (0, 2, 1, 0):
            w.nav.setCurrentRow(row)
            w.seek(60)
            assert w.t == 60 and w.i == row
            qtbot.wait(100)
        for index in range(w.ribbon.count()):
            w.ribbon.setCurrentIndex(index)
            assert w.tools.currentIndex() == index
            qtbot.wait(50)
        qtbot.waitUntil(lambda: w.job is None, timeout=240000)
    finally:
        monitor.stop()
    assert out.is_file() and media.probe(out) == dict(audio=True, width=1280, height=720, frames=450)
    assert asset_hashes(w) == source
    assert len(intervals) >= 15
    p95, longest = float(np.percentile(intervals, 95)), max(intervals)
    print(f"event-loop 50ms probe: n={len(intervals)}, p95={p95:.1f}ms, max={longest:.1f}ms")
    record_property("heartbeat_p95_ms", round(p95, 1))
    record_property("heartbeat_max_ms", round(longest, 1))
    # Proposed UX tolerance, not a performance claim about every machine.
    assert p95 <= 200 and longest <= 1000, "Editor stalled during playback/export"


def test_starter_export_audio_visual_boundaries(editor, tmp_path):
    w = editor
    data = deepcopy(w.data)
    # Exercise nonzero trim and timeline start on video, including silence around boundaries.
    clip = data["slides"][1]["layers"][-1]
    clip.update(start=15, offset=30, length=90)
    out = tmp_path / "starter-trimmed.mp4"
    ex.export(data, w.root, out, 720, mode="cpu")
    assert media.probe(out) == dict(audio=True, width=1280, height=720, frames=450)
    actual = pcm(out)
    assert abs(len(actual) - 15*48000) <= 2048, "audio duration drift (AAC padding allowance)"
    first = data["slides"][0]["layers"][-1]
    source1 = pcm(w.root / data["assets"][first["asset"]]["path"])
    source2 = pcm(w.root / data["assets"][clip["asset"]]["path"])
    lag_envelope(actual, source1, 0, 4.9)
    lag_envelope(actual, source2[48000:4*48000], 5.5, 3)
    for a, b in ((5.1, 5.4), (8.65, 9.8), (10.25, 14.8)):
        assert rms(actual[round(a*48000):round(b*48000)]) < .001, f"unexpected sound at {a}-{b}s"
    dec, preview = media.Decoder(), media.Decoder()
    try:
        dec.strict = preview.strict = True
        for t in (30, 149, 150, 164, 165, 200, 254, 255, 299, 300, 330):
            s = data["slides"][t//150]
            im = QImage(1280, 720, QImage.Format_RGBA8888)
            with QPainter(im) as p:
                p.scale(2/3, 2/3)
                render.paint(p, s, data, w.root, t%150, decoder=preview)
            delta = float(np.abs(rgb(im)-rgb(dec(out, t))).mean())
            print(f"frame {t}: preview/export RGB mean error={delta:.2f}")
            assert delta < 5.0, f"visual mismatch at frame {t}"
    finally:
        dec.clear()
        preview.clear()


def test_cancel_running_export_and_retry(editor, qtbot, tmp_path):
    w = editor
    out = tmp_path / "retry.mp4"
    background(w, w.data, out, 1080)
    assert w.job is not None
    w.exports.interrupt()
    qtbot.waitUntil(lambda: w.job is None, timeout=60000)
    assert not out.exists()
    assert w.exports.tree.topLevelItem(0).text(2) == "Cancelled"
    background(w, dict(w.data, slides=[w.slides[0]]), out, 720)
    qtbot.waitUntil(lambda: w.job is None, timeout=120000)
    assert media.probe(out)["frames"] == 150
    original = out.read_bytes()
    with pytest.raises(FileExistsError):
        ex.export(w.data, w.root, out, 720, mode="cpu")
    assert out.read_bytes() == original


def test_narration_pause_and_retake_without_model(editor, tmp_path, monkeypatch):
    w = editor
    class ToneModel:
        def create(self, text, *, voice, lang, speed):
            assert voice in ("af_heart", "af_sky") and lang == "en-us"
            return .2 * np.sin(np.arange(12000)*.1), 24000
    monkeypatch.setattr(ai, "synthesizer", lambda: ToneModel())
    original = asset_hashes(w)
    s = w.slides[2]
    s["notes"] = "One [pause 0.5] two"
    for voice in ("af_heart", "af_sky"):
        path = tmp_path / "Voice-1.wav"
        ai.narrate(s["notes"], voice, path)
        with wave.open(str(path)) as f:
            assert (f.getframerate(), f.getnchannels(), f.getsampwidth()) == (24000, 1, 2)
            samples = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2")
        assert len(samples) == 36000 and not samples[12000:24000].any()
        assert samples[:12000].any() and samples[24000:].any()
        lecture.add_voices(w, [s], tmp_path, voice)
        narrator = [o for o in s["layers"] if o.get("narration")]
        assert len(narrator) == 1
        assert narrator[0]["script"] == s["notes"] and narrator[0]["voice"] == voice
        assert narrator[0]["start"] == 0 and narrator[0]["length"] == 45
        assert s["frames"] >= narrator[0]["length"] + 12
        assert db.check_assets(w.root, w.data) == 3
    assert all(asset_hashes(w)[k] == v for k,v in original.items())


def test_live_kokoro_starter_worker(editor, qtbot, tmp_path, record_property):
    if os.getenv("ACCEPTANCE_KOKORO") != "1":
        pytest.skip("Live Kokoro opt-in: --kokoro and installed model files/runtime")
    if not models.available("Kokoro"):
        pytest.fail("Kokoro requested but model files or runtime are missing; no installation attempted")
    models.fetch("Kokoro", verify=True)  # only reads files and verifies expected SHA-256
    w = editor
    s = w.slides[2]  # no original tone mixed with narrator
    original = asset_hashes(w)
    snapshot = deepcopy(w.slides[:2])
    s["notes"] = "The starter project contains three slides. [pause 0.5] Listen to the sound."
    started = time.monotonic()
    done = []
    def apply(_, folder):
        lecture.add_voices(w, [s], folder, "af_heart")
        done.append(True)
    run(w, dict(mode="batch", scripts=[s["notes"]], voice="af_heart", speech={}), apply)
    elapsed = time.monotonic()-started
    record_property("kokoro_wall_seconds", round(elapsed, 2))
    print(f"real Kokoro CPU worker wall time: {elapsed:.2f}s")
    assert done and w.slides[:2] == snapshot
    clip = next(o for o in s["layers"] if o.get("narration"))
    voice = w.root / w.data["assets"][clip["asset"]]["path"]
    audio = pcm(voice)
    assert rms(audio) > .01 and 2 < len(audio)/48000 < 60
    assert s["frames"] >= clip["length"] + 12
    out = tmp_path / "narrated.mp4"
    ex.export(dict(w.data, slides=[s]), w.root, out, 720, mode="cpu")
    assert abs(media.probe(out)["frames"] - s["frames"]) <= 1
    lag_envelope(pcm(out), audio, 0, len(audio)/48000-.1)
    assert all(asset_hashes(w)[k] == v for k,v in original.items())


def test_dialog_sizes_and_cancel(editor, qtbot, record_property):
    w = editor
    results = {}
    def inspect(name, action, multiline):
        def check():
            d = QApplication.activeModalWidget()
            try:
                if d is None:
                    results[name] = {"error": "no modal dialog"}
                    return
                box = d.findChild(multiline)
                buttons = d.findChild(QDialogButtonBox)
                area = d.screen().availableGeometry()
                results[name] = dict(width=d.width(), height=d.height(),
                    editor_height=box.height() if box else 0,
                    buttons_visible=bool(buttons and buttons.isVisible()),
                    fits=area.contains(d.frameGeometry()),
                    min_width=min(700, max(1, area.width() - 60)),
                    min_height=min(350, max(1, area.height() - 100)),
                    min_editor_height=150 if area.height() >= 450 else max(1, (area.height() - 100)//3))
                if box:
                    box.setPlainText("A cancelled edit")
            finally:
                if d is not None:
                    d.reject()
        QTimer.singleShot(100, check)
        action()
    from PySide6.QtWidgets import QPlainTextEdit
    notes = w.s["notes"]
    lecture_menu = next(a.menu() for a in w.menuBar().actions() if a.text() == "Lecture")
    script = next(a for a in lecture_menu.actions() if a.text() == "Edit script…")
    inspect("equation", lambda: equation_editor(w, True, "x"), QPlainTextEdit)
    inspect("speaker_notes", script.trigger, QPlainTextEdit)
    inspect("narrate_script", lambda: lecture.narrate(w), QPlainTextEdit)
    print("dialog measurements:", json.dumps(results))
    record_property("dialog_geometry", json.dumps(results))
    assert w.s["notes"] == notes
    failures = []
    for name, info in results.items():
        if not (info.get("width", 0) >= info.get("min_width", 700)
                and info.get("height", 0) >= info.get("min_height", 350)
                and info.get("editor_height", 0) >= info.get("min_editor_height", 150)
                and info.get("buttons_visible")):
            failures.append(f"{name}: {info}")
        if QApplication.platformName() in ("xcb", "wayland", "wayland-egl") and not info.get("fits"):
            failures.append(f"{name} offscreen: {info}")
    assert not failures, "Dialog usability gate: " + "; ".join(failures)


def test_recovery_after_abrupt_exit_and_corrupt_latest(editor, tmp_path, monkeypatch):
    w = editor
    root = w.root
    db.commit(root, w.data)
    original = (root / "manifest.json").read_bytes()
    source = asset_hashes(w)
    code = """
import os, sys
from pathlib import Path
from slidestudio import persistence as db
r = Path(sys.argv[1]); d = db.read(r/'manifest.json')
d['slides'][0]['notes'] = 'Recovered previous'
db.checkpoint(r, d)
d['slides'][0]['notes'] = 'Recovered latest'
db.checkpoint(r, d)
os._exit(47)
"""
    result = subprocess.run([sys.executable, "-c", code, str(root)], timeout=30)
    assert result.returncode == 47 and root in db.pending()
    assert db.recoverable(root)[1]["slides"][0]["notes"] == "Recovered latest"
    latest = root / "recovery/latest.json"
    altered = json.loads(latest.read_text())
    altered["slides"][0]["notes"] = "tampered checksum"
    latest.write_text(json.dumps(altered))
    path, recovered = db.recoverable(root)
    assert path.name == "previous.json"
    assert recovered["slides"][0]["notes"] == "Recovered previous"
    from slidestudio.professional import recover
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a: (str(root), True))
    recover(w)
    assert w.dirty and w.s["notes"] == "Recovered previous"
    assert (root/"manifest.json").read_bytes() == original and asset_hashes(w) == source
    assert w.save() and root not in db.pending()
    assert db.check_assets(root, db.read(root/"manifest.json")) == 2


def test_recovery_immediate_edit_checkpoint(editor):
    """Proposed release gate: recent edits should survive sudden closure, without a 20s wait."""
    w = editor
    w.backup()
    w.before()
    w.s["notes"] = "Newest unsaved note"
    w.redraw()
    assert db.recoverable(w.root)[1]["slides"][0]["notes"] == w.s["notes"], (
        "Recent edit is not checkpointed yet; 1.7 periodic autosave can lose edits before the next tick"
    )


def test_native_audio_seek_clock_alignment(editor, qtbot, record_property):
    from PySide6.QtMultimedia import QMediaDevices, QMediaPlayer
    if QApplication.platformName() not in ("xcb", "wayland", "wayland-egl"):
        pytest.skip("Native desktop required for Qt media clock probe")
    if QMediaDevices.defaultAudioOutput().isNull():
        pytest.skip("No default audio output; physical audio checks outstanding")
    w = editor
    errors = []
    for row in (0, 1):
        w.nav.setCurrentRow(row)
        w.seek(60)
        w.toggle()
        try:
            qtbot.waitUntil(lambda: bool(w.players) and
                next(iter(w.players.values()))[0].playbackState() == QMediaPlayer.PlayingState,
                timeout=3000)
            qtbot.wait(450)
            for _ in range(4):
                p, _ = next(iter(w.players.values()))
                delta = p.position() - round(w.t*1000/30)
                errors.append(delta)
                qtbot.wait(100)
        finally:
            w.stop()
        assert not w.players and not w.tick.isActive()
    print("native player position minus playhead (ms):", errors)
    record_property("native_audio_clock_deltas_ms", str(errors))
    assert max(map(abs, errors)) <= 200, "Qt player clock diverges after nonzero seek"


def test_narration_incomplete_batch_is_atomic(editor, tmp_path):
    w = editor
    before = deepcopy(w.data)
    hashes = asset_hashes(w)
    source = w.root / w.data["assets"][w.slides[0]["layers"][-1]["asset"]]["path"]
    (tmp_path/"Voice-1.wav").write_bytes(source.read_bytes())
    with pytest.raises((OSError, subprocess.CalledProcessError)):
        lecture.apply_voices(w, w.slides[:2], tmp_path, "af_heart")
    assert w.data == before and asset_hashes(w) == hashes
    actual = {str(p.relative_to(w.root)) for p in (w.root/"assets").iterdir()}
    assert actual == set(hashes), "Failed batch leaked staged asset files into project"


def test_starter_full_hd_and_separate_exports(editor, tmp_path, record_property):
    w = editor
    source = asset_hashes(w)
    out = tmp_path / "full-hd.mp4"
    start = time.monotonic()
    ex.export(w.data, w.root, out, 1080, mode="cpu")
    wall = time.monotonic() - start
    print(f"1080p CPU starter export: {wall:.2f}s wall, 15s media")
    record_property("full_hd_cpu_wall_seconds", round(wall, 2))
    assert media.probe(out) == dict(audio=True, width=1920, height=1080, frames=450)
    audio = pcm(out)
    assert rms(audio[:48000]) > .01 and rms(audio[5*48000:6*48000]) > .01
    assert rms(audio[11*48000:14*48000]) < .001
    folder = tmp_path / "separate"
    folder.mkdir()
    ex.separate(w.data, w.root, folder, 720, mode="cpu")
    assert sorted(p.name for p in folder.iterdir()) == [f"Slide-{i:03d}.mp4" for i in (1,2,3)]
    for i, path in enumerate(sorted(folder.iterdir())):
        assert media.probe(path) == dict(audio=True, width=1280, height=720, frames=150)
        level = rms(pcm(path))
        assert (level > .01) if i < 2 else (level < .001)
    assert asset_hashes(w) == source
