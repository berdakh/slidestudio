import subprocess
import wave

import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QPushButton

from slidestudio import media, studio
from slidestudio.domain import layer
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


@pytest.mark.parametrize("ruler", [False, True])
def test_audio_file_drop(tmp_path, tone, qtbot, monkeypatch, ruler):
    from PySide6.QtCore import QMimeData, QUrl
    from PySide6.QtGui import (
        QDragEnterEvent,
        QDragLeaveEvent,
        QDragMoveEvent,
        QDropEvent,
    )

    w = Studio()
    w.root = tmp_path
    w.saved = True
    w.confirm = lambda: True
    w.error = lambda message: pytest.fail(str(message))
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    monkeypatch.setattr(w, "import_paths", lambda *_: pytest.fail("Generic import"))
    w.lanes.magnify(4)
    w.lanes.scroll.setValue(225)
    qtbot.wait(50)
    view = w.lanes.ruler if ruler else w.tracks.viewport()
    left, scale, first = w.lanes.mapping()
    assert first == 225
    start = 300 if ruler else 283
    pos = QPoint(round(left + (start - first) * scale), 16)
    mp3 = tmp_path / "Second mic.MP3"
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(tone), str(mp3)], check=True)
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(p)) for p in (tone, mp3)])
    flags = (Qt.CopyAction | Qt.MoveAction, mime, Qt.LeftButton, Qt.NoModifier)
    marker = w.voice_ranges.audio_drop
    old = w.snapshot()
    for cancel in (True, False):
        enter = QDragEnterEvent(QPoint(left, 16), *flags)
        QApplication.sendEvent(view, enter)
        assert enter.isAccepted()
        move = QDragMoveEvent(pos, *flags)
        QApplication.sendEvent(view, move)
        assert marker.line.isVisible() and str(start) in marker.label.text()
        if cancel:
            QApplication.sendEvent(view, QDragLeaveEvent())
            assert not marker.line.isVisible() and w.snapshot() == old
    drop = QDropEvent(pos, *flags)
    QApplication.sendEvent(view, drop)
    assert drop.isAccepted() and drop.dropAction() == Qt.CopyAction
    assert not marker.label.isVisible()
    qtbot.waitUntil(lambda: len(w.layers) == 3, timeout=5000)
    assert [o["start"] for o in w.layers[1:]] == [start, start]
    assert w.s["frames"] == start + max(o["length"] for o in w.layers[1:])
    assert w.t == start and w.lanes.zoom == 4
    assert tone.is_file() and mp3.is_file()
    w.history(False)
    assert w.snapshot() == old


def test_audio_drop_rejects_remote_and_move_only(tmp_path, qtbot):
    from PySide6.QtCore import QMimeData, QUrl
    from PySide6.QtGui import QDragEnterEvent

    w = Studio()
    w.confirm = lambda: True
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    marker = w.voice_ranges.audio_drop
    local = QUrl.fromLocalFile(str(tmp_path / "recording.wav"))
    for urls, action in [
        ([local], Qt.MoveAction),
        ([QUrl("https://example.org/voice.mp3")], Qt.CopyAction),
        ([local, QUrl.fromLocalFile(str(tmp_path / "video.mp4"))], Qt.CopyAction),
    ]:
        mime = QMimeData()
        mime.setUrls(urls)
        event = QDragEnterEvent(
            QPoint(300, 16), action, mime, Qt.LeftButton, Qt.NoModifier
        )
        assert marker.eventFilter(w.tracks.viewport(), event)
        assert not event.isAccepted() and not marker.line.isVisible()


@pytest.mark.parametrize("cut_directly", [False, True])
def test_select_time_range_and_cut_long_audio(tmp_path, qtbot, monkeypatch, cut_directly):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QDialogButtonBox, QLineEdit

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    w.confirm = lambda: True
    qtbot.addWidget(w)
    w.show()
    w.s["frames"] = 2 * 3600 * 30
    w.layers[:] = [dict(layer("Audio", "Long audio"), length=w.s["frames"], offset=90)]
    w.redraw()
    w.tracks.setCurrentRow(0)

    invalid_buttons_enabled = []

    def choose():
        dialog = QApplication.activeModalWidget()
        start, end = dialog.findChildren(QLineEdit)
        buttons = dialog.findChild(QDialogButtonBox)
        ok = buttons.button(QDialogButtonBox.Ok)
        cut = next(b for b in buttons.buttons() if b.text() == "Cut range")
        start.setText("01:10:30.500")
        end.setText("01:10:20")
        invalid_buttons_enabled.extend([ok.isEnabled(), cut.isEnabled()])
        end.setText("01:10:32.000")
        (cut if cut_directly else ok).click()

    QTimer.singleShot(25, choose)
    ranges = w.voice_ranges
    ranges.enter_time.trigger()
    start, end = 126915, 126960
    assert invalid_buttons_enabled == [False, False]
    if not cut_directly:
        assert ranges.selected == (0, start, end)
        first = w.lanes.scroll.value()
        assert first <= start < end <= first + w.lanes.span()
        assert w.lanes.span() < 100
        assert not w.dirty
        ranges.prepare()
        ranges.cut.trigger()
    assert [(o["start"], o["length"], o["offset"]) for o in w.layers] == [
        (0, start, 90),
        (start, 216000 - end, end + 90),
    ]
    assert w.voice_ranges.clipboard[2] == end - start
    w.history(False)
    assert len(w.layers) == 1 and w.layers[0]["length"] == 216000


def test_ctrl_scroll_and_touchpad_pinch_zoom_timeline(qtbot, tmp_path, monkeypatch):
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QNativeGestureEvent, QPointingDevice, QWheelEvent

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    w.s["frames"] = 216000
    w.lanes.magnify(1)
    x, _, _ = w.lanes.mapping()
    ruler = w.lanes.ruler
    point = QPointF(x + (ruler.width() - x) / 2, 28)
    frame = w.lanes.frame(point.x())
    wheel = QWheelEvent(
        point, ruler.mapToGlobal(point), QPoint(0, 60), QPoint(), Qt.NoButton,
        Qt.ControlModifier, Qt.ScrollUpdate, False,
    )
    QApplication.sendEvent(ruler, wheel)
    assert wheel.isAccepted() and w.lanes.zoom == 2
    assert abs(w.lanes.frame(point.x()) - frame) <= 1

    event = QNativeGestureEvent(
        Qt.ZoomNativeGesture, QPointingDevice.primaryPointingDevice(), 2,
        point, point, ruler.mapToGlobal(point), 0.2, QPointF(),
    )
    assert event.type() == QEvent.NativeGesture
    QApplication.sendEvent(ruler, event)
    assert event.isAccepted() and w.lanes.zoom == pytest.approx(2.4)
    assert abs(w.lanes.frame(point.x()) - frame) <= 1


def test_preview_selected_audio_range_from_timeline(tmp_path, qtbot, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    clock = [100.0]
    monkeypatch.setattr(studio, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    w = Studio()
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    w.s["frames"] = 90 * 30
    w.layers[:] = [dict(layer("Audio", "Lecture audio"), length=w.s["frames"])]
    w.redraw()
    w.lanes.magnify(1)
    ranges = w.voice_ranges
    actions = {action.text(): action for action in ranges.menu.actions()}
    ranges.prepare()
    assert not actions["Zoom to selected range"].isEnabled()
    actions["Select range by dragging"].trigger()
    assert ranges.range.isChecked()

    x, scale, _ = w.lanes.mapping()
    start = QPoint(round(x + 90 * scale), 25)
    end = QPoint(round(x + 1200 * scale), 25)
    view = w.tracks.viewport()
    qtbot.mousePress(view, Qt.LeftButton, pos=start)
    qtbot.mouseMove(view, pos=end)
    qtbot.mouseRelease(view, Qt.LeftButton, pos=end)
    a, b = w.lanes.frame(start.x()), w.lanes.frame(end.x())
    assert ranges.selected == (0, a, b)
    ranges.prepare()
    actions["Zoom to selected range"].trigger()
    first = w.lanes.scroll.value()
    assert w.lanes.zoom > 1
    assert first <= a < b <= first + w.lanes.span()
    actions["Fit entire timeline"].trigger()
    assert w.lanes.zoom == 1 and ranges.selected == (0, a, b)

    play = next(b for b in w.findChildren(QPushButton) if b.text() == "Play / Pause")
    w.seek(1500)
    qtbot.mouseClick(play, Qt.LeftButton)
    assert w.tick.isActive() and w.t == a
    clock[0] = w.epoch + (b - 0.5) / 30
    w.advance()
    assert w.tick.isActive() and w.t == b - 1
    clock[0] = w.epoch + (b + 0.5) / 30
    w.advance()
    assert not w.tick.isActive() and w.t == b - 1
    assert ranges.selected == (0, a, b)

    actions["Play selected range"].trigger()
    assert w.tick.isActive() and w.t == a
    qtbot.mouseClick(play, Qt.LeftButton)
    assert not w.tick.isActive()
    ranges.clear()
    w.seek(1500)
    qtbot.mouseClick(play, Qt.LeftButton)
    clock[0] = w.epoch + 1600.5 / 30
    w.advance()
    assert w.tick.isActive() and w.t == 1600
    w.stop()


def test_native_pinch_in_and_out_over_selected_waveform(tmp_path, qtbot, monkeypatch):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QCursor, QNativeGestureEvent, QPointingDevice

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    qtbot.addWidget(w)
    w.resize(1250, 760)
    w.show()
    qtbot.waitExposed(w)
    w.activateWindow()
    qtbot.waitUntil(w.isActiveWindow)
    w.s["frames"] = 216000
    w.layers[:] = [dict(layer("Audio", "Lecture audio"), length=w.s["frames"])]
    w.redraw()
    w.seek(100000)
    w.lanes.magnify(2)
    w.voice_ranges.selected = selection = (0, 99000, 101000)
    w.voice_ranges.update_selection()
    viewport = w.tracks.viewport()
    x, _, _ = w.lanes.mapping()
    point = QPointF(x + 150, 25)
    anchor = w.lanes.frame(point.x())

    def pinch(point, delta):
        global_position = viewport.mapToGlobal(point)
        window_position = w.mapFromGlobal(global_position)
        event = QNativeGestureEvent(
            Qt.ZoomNativeGesture, QPointingDevice.primaryPointingDevice(), 2,
            window_position, window_position, global_position, delta, QPointF(),
        )
        QApplication.sendEvent(w.windowHandle(), event)

    pinch(point, 0.25)
    assert w.lanes.zoom == pytest.approx(2.5)
    assert abs(w.lanes.frame(point.x()) - anchor) <= 1
    pinch(point, -0.20)
    assert w.lanes.zoom == pytest.approx(2)
    assert abs(w.lanes.frame(point.x()) - anchor) <= 1
    assert w.voice_ranges.selected == selection
    pinch(QPointF(x - 10, 25), 0.25)
    assert w.lanes.zoom == pytest.approx(2)

    original = QCursor.pos()
    try:
        QCursor.setPos(viewport.mapToGlobal(point.toPoint()))
        keys = Qt.ControlModifier | Qt.KeypadModifier
        qtbot.keyClick(w.tracks, Qt.Key_Plus, keys)
        assert w.lanes.zoom == pytest.approx(2.4)
        qtbot.keyClick(w.tracks, Qt.Key_Minus, keys)
        assert w.lanes.zoom == pytest.approx(2)
        assert w.voice_ranges.selected == selection
    finally:
        QCursor.setPos(original)


def test_split_audio_at_range_edges_and_move_playhead(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    w.confirm = lambda: True
    w.error = lambda message: pytest.fail(str(message))
    qtbot.addWidget(w)
    w.show()
    w.activateWindow()
    qtbot.waitUntil(w.isActiveWindow)
    w.layers[:] = [dict(layer("Audio", "Lecture"), start=15, length=180, offset=30)]
    w.redraw()
    w.tracks.setCurrentRow(0)
    w.tracks.setFocus()
    w.seek(105)
    qtbot.keyClick(w.tracks, Qt.Key_Right)
    assert w.t == 106
    qtbot.keyClick(w.tracks, Qt.Key_Left)
    assert w.t == 105
    zoom = {button.accessibleName(): button for button in w.findChildren(QPushButton)}
    qtbot.mouseClick(zoom["Zoom in"], Qt.LeftButton)
    assert w.lanes.zoom == 2
    qtbot.mouseClick(zoom["Zoom out"], Qt.LeftButton)
    assert w.lanes.zoom == 1

    w.voice_ranges.selected = (0, 45, 135)
    split = next(b for b in w.findChildren(QPushButton) if b.text() == "Split")
    qtbot.mouseClick(split, Qt.LeftButton)
    assert [(o["start"], o["length"], o["offset"]) for o in w.layers] == [
        (15, 30, 30), (45, 90, 60), (135, 60, 150),
    ]
    assert len({o["id"] for o in w.layers}) == 3
    assert w.index == 1
    assert [w.tracks.isRowHidden(i) for i in range(3)] == [False, False, False]
    w.voice_ranges.prepare()
    w.voice_ranges.move_up.trigger()
    assert [(o["start"], o["length"], o["offset"]) for o in w.layers] == [
        (45, 90, 60), (15, 30, 30), (135, 60, 150),
    ]
    assert w.index == 0
    w.history(False)
    w.history(False)
    assert [(o["start"], o["length"], o["offset"]) for o in w.layers] == [(15, 180, 30)]


def test_split_preview_starts_at_source_offset(qtbot, tmp_path, tone, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    w.confirm = lambda: True
    qtbot.addWidget(w)
    w.root = tmp_path
    w.saved = True
    w.attach(tone, 0)
    w.seek(12)
    w.split()
    assert [(o["start"], o["length"], o["offset"]) for o in w.layers if o["kind"] == "Audio"] == [
        (0, 12, 0), (12, 18, 12),
    ]
    w.toggle()
    player, _ = w.players[w.obj["id"]]
    positions = []
    player.positionChanged.connect(positions.append)
    try:
        qtbot.waitUntil(lambda: bool(positions), timeout=2000)
        assert positions[0] >= 400
    finally:
        w.stop()


def test_close_gap_before_audio_clip(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    w.confirm = lambda: True
    qtbot.addWidget(w)
    w.show()
    w.s["frames"] = 9000
    w.layers[:] = [
        dict(layer("Audio", "Second"), start=5200, length=400, offset=210),
        dict(layer("Audio", "First"), start=4400, length=600, offset=40, locked=True),
        dict(layer("Text", "Slide title"), start=5010),
        dict(layer("Audio", "Later"), start=5700, length=300),
        dict(layer("Audio", "Earlier"), start=4300, length=800),
    ]
    w.redraw()
    w.tracks.setCurrentRow(0)
    w.seek(5200)
    w.lanes.set_zoom(1024)
    ranges = w.voice_ranges
    menu = ranges.track_menu(0, 5200)
    action = next(action for action in menu.actions() if action.text() == "Close gap before clip")
    assert action.isEnabled()
    action.trigger()

    assert [(clip["start"], clip["length"], clip["offset"]) for clip in w.layers] == [
        (5100, 400, 210), (4400, 600, 40), (5010, 300, 0), (5700, 300, 0),
        (4300, 800, 0),
    ]
    assert w.s["frames"] == 9000 and w.t == 5100 and w.index == 0
    assert w.lanes.scroll.value() <= 5100 < w.lanes.scroll.value() + w.lanes.span()
    ranges.prepare()
    assert not action.isEnabled()
    w.history(False)
    assert w.layers[0]["start"] == 5200

    w.tracks.setCurrentRow(0)
    w.layers[0]["locked"] = True
    ranges.prepare()
    assert not action.isEnabled()
    w.layers[0]["locked"] = False
    w.layers[4]["length"] = 1000
    ranges.prepare()
    assert not action.isEnabled()


def test_close_all_audio_gaps_on_current_slide(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    w.confirm = lambda: True
    qtbot.addWidget(w)
    w.show()
    w.s["frames"] = 900
    w.layers[:] = [
        dict(layer("Audio", "Later"), start=360, length=20, offset=70),
        dict(layer("Audio", "First"), start=10, length=40, offset=20),
        dict(layer("Audio", "Overlapping A"), start=100, length=50, offset=90),
        dict(layer("Audio", "Overlapping B"), start=125, length=40),
        dict(layer("Text", "Slide title"), start=112),
        dict(layer("Audio", "Locked"), start=250, length=60, locked=True),
        dict(layer("Audio", "Touching locked"), start=310, length=20),
        dict(layer("Audio", "Linked"), start=410, length=30, group="sound"),
        dict(layer("Audio", "Last"), start=550, length=25),
    ]
    from copy import deepcopy
    from slidestudio.domain import slide

    w.slides.append(slide())
    w.slides[1]["layers"] = [dict(layer("Audio", "Other slide"), start=100)]
    other_slide = deepcopy(w.slides[1])
    before = deepcopy(w.layers)
    w.redraw()
    button = next(
        b for b in w.findChildren(QPushButton)
        if b.accessibleName() == "Close all audio gaps"
    )
    qtbot.mouseClick(button, Qt.LeftButton)

    assert [clip["start"] for clip in w.layers] == [330, 10, 50, 75, 112, 250, 310, 410, 440]
    assert [
        dict(clip, start=old["start"]) for clip, old in zip(w.layers, before, strict=True)
    ] == before
    assert w.s["frames"] == 900 and w.slides[1] == other_slide
    assert w.t == 50 and len(w.undo_stack) == 1
    qtbot.mouseClick(button, Qt.LeftButton)
    assert len(w.undo_stack) == 1
    w.history(False)
    assert w.layers == before
