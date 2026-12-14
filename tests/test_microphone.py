import subprocess
import wave

import numpy as np
import pytest
from PySide6.QtCore import QSettings

from slidestudio import capture, device_check
from slidestudio.microphone import Processing


def signal(tmp_path, name, values):
    p = tmp_path / name
    with wave.open(str(p), "wb") as f:
        f.setparams((1, 2, 24000, 0, "NONE", "NONE"))
        f.writeframes((values * 32767).astype("<i2").tobytes())
    return ["-i", str(p)]


def run(tmp_path, prefs, values, ref=None):
    args = prefs.arguments(
        signal(tmp_path, "voice.wav", values),
        signal(tmp_path, "ref.wav", ref) if ref is not None else None,
    )
    output = subprocess.check_output(
        ["ffmpeg", "-v", "error", *args, "-f", "f32le", "-"]
    )
    y = np.frombuffer(output, "<f4")
    assert len(y) == len(values) and np.isfinite(y).all()
    return y


def test_echo_residual(tmp_path):
    ref = np.random.default_rng(12).uniform(-0.3, 0.3, 96000)
    echo = np.roll(ref, 480) * 0.55
    voice = 0.12 * np.sin(2 * np.pi * 325 * np.arange(len(ref)) / 24000)
    voice[:48000] = 0
    result = run(tmp_path, Processing(echo=True), voice + echo, ref)
    ratio = result[24000:48000].std() / echo[24000:48000].std()
    correlation = np.corrcoef(result[50000:], voice[50000:])[0, 1]
    print(
        "Echo attenuation dB",
        -20 * np.log10(ratio),
        "speech proxy correlation",
        correlation,
    )
    assert ratio < 0.1 and correlation > 0.8
    assert not np.any(run(tmp_path, Processing(echo=True), np.zeros_like(ref), ref))
    combined = run(tmp_path, Processing("Medium", True, True), voice + echo, ref)
    assert combined[-24000:].std() > 0.01


def test_noise_and_gain(tmp_path):
    noise = np.random.default_rng(11).uniform(-0.018, 0.018, 72000)
    denoised = run(tmp_path, Processing("Medium"), noise)
    print("Noise attenuation dB", 20 * np.log10(noise.std() / denoised[24000:].std()))
    assert denoised[24000:].std() < noise.std() * 0.7
    data = np.sin(2 * np.pi * 300 * np.arange(len(noise)) / 24000)
    data[:36000] *= 0.06
    result = run(tmp_path, Processing(automatic=True), data)
    print(
        "Quiet gain",
        result[24000:34000].std() / data[24000:34000].std(),
        "loud peak",
        abs(result[-12000:]).max(),
    )
    assert result[24000:34000].std() > data[24000:34000].std() * 1.5
    assert 0.45 < abs(result[-12000:]).max() < 0.92


def test_reference(monkeypatch):
    monkeypatch.setattr(
        device_check,
        "pulse",
        lambda *a: "0 dock.monitor pulse" if a[0] == "list" else "dock",
    )
    assert Processing(echo=True).reference(None)[-1] == "dock.monitor"
    assert Processing().reference("missing") is None
    with pytest.raises(ValueError, match="speaker monitor"):
        Processing(echo=True).reference("missing")


def test_test_and_take(qtbot, tmp_path, monkeypatch):
    settings = QSettings(str(tmp_path / "v.ini"), QSettings.IniFormat)
    monkeypatch.setattr(device_check, "outputs", list)
    monkeypatch.setattr(device_check, "pulse", lambda *a: "")
    mic = ["-f", "lavfi", "-i", "sine=frequency=250:r=24000:d=5"]
    ref = ["-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono:d=5"]
    monkeypatch.setattr(Processing, "reference", lambda *a: ref)
    p = device_check.DeviceCheck(None, settings, {"Audio": {"Mic": mic}}, True)
    qtbot.addWidget(p)
    p.noise.setCurrentText("Medium")
    p.echo.setChecked(True)
    p.automatic.setChecked(True)
    p.buttons["Audio"].click()
    qtbot.waitUntil(lambda: p.process is None, timeout=10000)
    assert p.sample, p.status.text()
    sample = p.sample
    p.accept()
    take = capture.Session(tmp_path)
    take.processing = Processing.load(settings)
    assert take.processing == Processing("Medium", True, True)
    take.reference = ref
    take.start("Audio", mic)
    _, proc, path, _ = take.jobs[0]
    assert proc.wait(timeout=10) == 0, path.with_suffix(".log").read_text()
    assert (take.folder / "levels.txt").stat().st_size
    audio = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-"]
    )
    assert sample == audio


def test_filter_compatibility(monkeypatch):
    from slidestudio import microphone

    monkeypatch.setattr(microphone, "filter_help", lambda name: "out_mode")
    args = Processing("Medium", echo=True).arguments(["mic"], ["monitor"])
    graph = args[args.index("-filter_complex") + 1]
    assert "out_mode=n" in graph and "apad" in graph
    monkeypatch.setattr(microphone, "filter_help", lambda name: "noise_reduction error")
    args = Processing("Medium", echo=True).arguments(["mic"], ["monitor"])
    graph = args[args.index("-filter_complex") + 1]
    assert "out_mode=o" in graph and "apad" not in graph
