import subprocess
import wave

import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QFileDialog

from slidestudio import media
from slidestudio import persistence as db
from slidestudio import track_audio as audio
from slidestudio.studio import Studio


@pytest.fixture
def tone(tmp_path):
    path = tmp_path / "Microphone A.wav"
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, 48000, 0, "NONE", "NONE"))
        samples = np.sin(np.arange(48000) * np.pi / 48) * 20000
        samples[:16000] = 0
        f.writeframes(samples.astype("<i2").tobytes())
    return path


@pytest.mark.parametrize("ext", audio.FORMATS)
def test_formats_and_edits(tmp_path, tone, ext):
    source = tone.read_bytes()
    assets, clips = audio.stage(tmp_path, [tone], 90)
    clips[0].update(offset=10, length=15, mute=True, gain=50, fade_in=6)
    path = tmp_path / ("edited" + ext)
    audio.encode(tmp_path, assets, clips, path)
    assert abs(media.probe(path)["frames"] - 15) <= 1
    raw = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-"]
    )
    samples = np.abs(np.frombuffer(raw, dtype="<i2"))
    assert samples[:1600].max() < 2200
    assert 5000 < samples[15000:22000].max() < 12000
    with pytest.raises(FileExistsError):
        audio.encode(tmp_path, assets, clips, tone)
    assert tone.read_bytes() == source


def test_mix_timing(tmp_path, tone):
    assets, clips = audio.stage(tmp_path, [tone, tone], 60)
    clips[1]["start"] = 105
    path = tmp_path / "mix.wav"
    audio.encode(tmp_path, assets, clips, path)
    with wave.open(str(path), "rb") as f:
        assert f.getnframes() == 75 * 1600
        samples = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2").reshape(
            -1, 2
        )
        assert samples[20 * 1600 : 25 * 1600].max() > 5000
        assert not samples[30 * 1600 : 45 * 1600].any()
        assert samples[60 * 1600 :].max() > 5000


def test_batch_failure(tmp_path, tone):
    with pytest.raises(subprocess.CalledProcessError):
        audio.stage(tmp_path, [tone, tmp_path / "missing.mp3"], 0)
    assert not list((tmp_path / "assets").iterdir())
    assert tone.is_file()


def test_timeline_exchange(tmp_path, tone, qtbot, monkeypatch):
    w = Studio()
    w.root = tmp_path
    w.saved = True
    w.confirm = lambda: True
    w.error = lambda msg: pytest.fail(str(msg))
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    assets, clips = audio.stage(tmp_path, [tone], 0)
    w.data["assets"].update(assets)
    w.layers.extend([clips[0], dict(w.layers[0], id="last")])
    w.redraw()
    w.seek(291)
    before = w.snapshot()

    def action(prefix):
        w.tracks.scrollToItem(w.tracks.item(1))
        y = w.tracks.visualItemRect(w.tracks.item(1)).center().y()
        qtbot.mouseClick(w.tracks.viewport(), Qt.RightButton, pos=QPoint(40, y))
        menu = QApplication.activePopupWidget()
        w.tracks.customContextMenuRequested.emit(QPoint(40, y))
        assert QApplication.activePopupWidget() is menu
        assert any(a.text() == "More timeline tools" for a in menu.actions())
        item = next(a for a in menu.actions() if a.text().startswith(prefix))
        qtbot.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(item).center())

    mp3 = tmp_path / "Microphone B.mp3"
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda *a, **k: (str(mp3.with_suffix("")), "MP3 (*.mp3)"),
    )
    action("Export voice track")
    assert mp3.is_file()
    monkeypatch.setattr(
        QFileDialog, "getOpenFileNames", lambda *a, **k: ([str(tone), str(mp3)], "")
    )
    action("Import audio below")
    assert [o["text"] for o in w.layers[2:4]] == [tone.name, mp3.name]
    assert [o["start"] for o in w.layers[2:4]] == [291, 291]
    assert w.s["frames"] == max(o["start"] + o["length"] for o in w.layers)
    assert w.layers[-1]["id"] == "last"
    mp3.unlink()
    db.check_assets(tmp_path, w.data)
    w.history(False)
    assert w.snapshot() == before
    w.history(True)
    assert len(w.layers) == 5


def test_import_first_track_and_cancel(tmp_path, tone, qtbot, monkeypatch):
    w = Studio()
    w.root = tmp_path
    w.saved = True
    w.confirm = lambda: True
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    ranges = w.voice_ranges
    ranges.prepare()
    assert not ranges.export_action.isEnabled()
    action = next(
        a for a in ranges.menu.actions() if a.text().startswith("Import audio")
    )
    old = w.snapshot()
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a: ([], ""))
    action.trigger()
    assert old == w.snapshot()
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a: ([str(tone)], ""))
    action.trigger()
    ranges.prepare()
    assert ranges.export_action.isEnabled()
    assert w.obj["kind"] == "Audio"
    assert w.obj["start"] == 0


def test_combined_menu_and_external_drive(tmp_path, tone, qtbot, monkeypatch):
    w = Studio()
    w.root = tmp_path
    w.saved = True
    w.confirm = lambda: True
    w.error = lambda msg: pytest.fail(str(msg))
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    assets, clips = audio.stage(tmp_path, [tone, tone], 0)
    for clip in clips:
        clip["recording"] = "Audio"
    clips[1]["start"] = 60
    w.data["assets"].update(assets)
    w.layers.extend(clips)
    w.redraw()
    w.voice_ranges.combined.trigger()
    menu = w.voice_ranges.track_menu(1, 15)
    path = tmp_path / "both"
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *a, **kw: (str(path), "WAV (*.wav)")
    )

    def no_links(src, dst):
        raise OSError("Drive does not support links")

    monkeypatch.setattr(audio.os, "link", no_links)
    next(a for a in menu.actions() if a.text().startswith("Export combined")).trigger()
    assert media.probe(path.with_suffix(".wav"))["frames"] == 90
    path = tmp_path / "single"
    next(a for a in menu.actions() if a.text() == "Export voice track…").trigger()
    assert media.probe(path.with_suffix(".wav"))["frames"] == 30
