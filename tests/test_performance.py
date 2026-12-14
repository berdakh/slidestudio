import sys
import subprocess
import os
from types import SimpleNamespace
from PySide6.QtGui import QImage
from PySide6.QtCore import QTimer, QSettings
from PySide6.QtWidgets import QApplication, QComboBox
import pytest
from slidestudio import (
    acceleration as acc,
    export as ex,
    render,
    ai,
    performance as perf,
    media,
    persistence as db,
)
from slidestudio.domain import project, slide
from slidestudio.studio import Studio


@pytest.mark.parametrize(
    "key,codec",
    [
        ("nvenc", "h264_nvenc"),
        ("qsv", "h264_qsv"),
        ("vaapi", "h264_vaapi"),
        ("cpu", "libx264"),
    ],
)
def test_codec(key, codec):
    prefix, args = acc.encoding(key, "/dev/dri/renderD128", 30)
    assert codec in args and "fps=30" in args[1]
    assert ("hwupload" in args[1]) == (key == "vaapi")
    assert bool(prefix) == (key in ("qsv", "vaapi"))


def test_select(monkeypatch):
    monkeypatch.setattr(
        acc,
        "probes",
        lambda h: [("nvenc", "", "failed"), ("vaapi", "card", ""), ("cpu", "", "")],
    )
    assert acc.choose("auto", 720) == ("vaapi", "card")
    assert acc.choose("cpu", 720) == ("cpu", "")
    with pytest.raises(RuntimeError):
        acc.choose("nvenc", 720)
    with pytest.raises(ValueError):
        acc.encoding("vaapi")


def test_detect():
    assert any(k == "cpu" and not e for k, _, e in acc.probes(720))
    assert acc.choose("auto", 720)[0] in acc.NAMES


def test_retry(qapp, monkeypatch, tmp_path):
    real = ex._encode
    seen = []
    monkeypatch.setattr(acc, "choose", lambda mode, h: ("nvenc", ""))

    def run(*args):
        seen.append(args[-2])
        if args[-2] == "nvenc":
            raise ex.EncodeFailure("encoder unavailable")
        return real(*args)

    monkeypatch.setattr(ex, "_encode", run)
    d = project()
    d["slides"][0]["frames"] = 15
    path = tmp_path / "out.mp4"
    ex.export(d, tmp_path, path, 360)
    assert seen == ["nvenc", "cpu"] and media.probe(path)["frames"] == 15
    with pytest.raises(ex.EncodeFailure):
        ex.export(d, tmp_path, tmp_path / "fail.mp4", 360, mode="nvenc")
    assert seen[-2:] == ["cpu", "nvenc"]


@pytest.mark.parametrize(
    "change",
    [
        dict(start=1),
        dict(length=75),
        dict(motion="fade"),
        dict(fade_out=3),
        dict(fade_in=4),
        dict(keys=[1]),
        dict(reveals=[0, 15]),
        dict(kind="Video"),
        dict(kind="Ink"),
    ],
)
def test_dynamic(change):
    d = project()
    assert ex.step(d) == 30
    d["slides"][0]["layers"][0].update(change)
    assert ex.step(d) == 1


def test_static_boundaries(qapp, tmp_path):
    d = project()
    d["slides"] = [
        dict(slide(), frames=45, bg="#ff0000"),
        dict(slide(), frames=75, bg="#0000ff"),
    ]
    assert ex.step(d) == 15
    path = tmp_path / "v.mp4"
    ex.export(d, tmp_path, path, 360)
    dec = media.Decoder()
    assert dec(path, 44).pixelColor(50, 50).red() > 240
    assert dec(path, 45).pixelColor(50, 50).blue() > 240
    dec.clear()
    assert not dec.sources
    assert media.probe(path)["frames"] == 120


def test_bounded_pcm(tmp_path):
    d = project()
    d["slides"] = [dict(slide(), frames=i) for i in (13, 29, 7)]
    path = tmp_path / "m.pcm"
    steps = []
    ex.premix(d, tmp_path, path, lambda: False, steps.append)
    assert len(steps) == 3 and steps[-1].endswith("3 of 3")
    assert path.read_bytes() == bytes(49 * 6400)
    with pytest.raises(RuntimeError):
        ex.premix(d, tmp_path, tmp_path / "cancel", lambda: True)


def test_image_lru(tmp_path):
    cache = render.ImageCache(800)
    paths = [tmp_path / f"{i}.bmp" for i in range(4)]
    for i, path in enumerate(paths):
        im = QImage(10, 10 if i != 3 else 50, QImage.Format_RGB32)
        im.fill(0)
        assert im.save(str(path))
    for i in [0, 1, 0, 2, 3]:
        assert not cache(paths[i]).isNull()
    assert list(cache.items) == [paths[0], paths[2]]
    assert cache.used == 800
    cache.clear()
    assert not cache.used and not cache.items


def test_whisper_bounded(monkeypatch):
    calls = []

    def window(model, path, offset, length, terms):
        calls.append((offset, length))
        return [[0, length + 2, "word"]]

    monkeypatch.setattr(ai, "window", window)
    monkeypatch.setattr(ai, "whisper_engine", lambda size: None)
    assert ai.transcribe("x", 55, 3610) == [
        [0, 1800, "word"],
        [1800, 3600, "word"],
        [3600, 3610, "word"],
    ]
    assert calls == [(55, 1800), (1855, 1800), (3655, 10)]


def test_whisper_fallback(monkeypatch):
    gpu = SimpleNamespace(model=SimpleNamespace(device="cuda"))
    monkeypatch.setattr(ai, "whisper_engine", lambda size: gpu)
    monkeypatch.setattr(ai, "cpu_whisper", lambda size: "cpu")

    def window(device, *args):
        if device is gpu:
            raise RuntimeError("CUDA failed")
        return [[0, 10, "recovered"]]

    monkeypatch.setattr(ai, "window", window)
    assert ai.transcribe("x", 0, 10)[0][-1] == "recovered"


def test_ort_fallback(monkeypatch):
    choices = []

    def create(path, sess_options, providers):
        choices.append(providers[0])
        if len(providers) > 1:
            raise RuntimeError("failed")
        return path

    monkeypatch.delenv("SLIDESTUDIO_AI", raising=False)
    monkeypatch.setitem(
        sys.modules,
        "onnxruntime",
        SimpleNamespace(
            SessionOptions=SimpleNamespace,
            disable_telemetry_events=lambda: None,
            get_available_providers=lambda: ["CUDAExecutionProvider"],
            InferenceSession=create,
        ),
    )
    assert ai.session("model") == "model"
    assert choices == ["CUDAExecutionProvider", "CPUExecutionProvider"]


def test_settings(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(
        perf,
        "settings",
        lambda: QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat),
    )
    w = Studio()
    qtbot.addWidget(w)

    def choose():
        dlg = QApplication.activeModalWidget()
        boxes = dlg.findChildren(QComboBox)
        boxes[0].setCurrentIndex(4)
        boxes[1].setCurrentIndex(1)
        boxes[2].setCurrentIndex(0)
        dlg.accept()

    QTimer.singleShot(30, choose)
    w.commands["Performance"].trigger()
    assert w.encoder == w.ai_device == "cpu" and render.image.limit == 32 * 1024**2
    perf.settings().clear()
    perf.initialize(w)


def test_native_guard():
    result = subprocess.run(
        [sys.executable, "-m", "slidestudio", "--desktop-check"],
        env={
            k: v
            for k, v in os.environ.items()
            if k not in ("DISPLAY", "WAYLAND_DISPLAY")
        },
        capture_output=True,
        text=True,
    )
    assert result.returncode and "No active" in result.stderr


def test_offscreen(qapp):
    if qapp.platformName() == "offscreen":
        with pytest.raises(RuntimeError):
            perf.desktop_check(qapp, None)


def test_clear_on_switch(tmp_path, qtbot):
    w = Studio()
    qtbot.addWidget(w)
    w.peaks["old"] = b"123"
    db.prepare(tmp_path)
    w.reset(project(), tmp_path, True)
    assert w.peaks == {}
