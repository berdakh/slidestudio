import pytest
from PySide6.QtCore import QPoint, Qt

from slidestudio import capture
from slidestudio import persistence as db
from slidestudio.domain import layer
from slidestudio.studio import Studio
from slidestudio.voice_track import splice


def take(start, length=90):
    return dict(
        layer("Audio", "Voice"),
        recording="Audio",
        group="",
        start=start,
        length=length,
        offset=10,
    )


def test_overlap_and_locked():
    a, b = take(0), take(80)
    other = take(130)
    ids = {a["id"], b["id"]}
    clips, cut = splice([a, b, other], ids, 60, 100)
    assert [(o["start"], o["length"], o["offset"]) for o in clips] == [
        (0, 60, 10),
        (60, 70, 30),
        (130, 90, 10),
    ]
    assert [(o["start"], o["length"], o["offset"]) for o in cut] == [
        (0, 30, 70),
        (20, 20, 10),
    ]
    assert a["length"] == 90
    b["locked"] = True
    with pytest.raises(ValueError):
        splice([a, b], ids, 10, 20)


@pytest.fixture
def editor(qtbot, tmp_path, monkeypatch):
    w = Studio()
    w.root = tmp_path
    db.prepare(w.root)
    w.saved = True
    w.confirm = lambda: True
    qtbot.addWidget(w)
    w.show()
    monkeypatch.setattr(
        capture,
        "devices",
        lambda *a, **kw: {
            "Audio": {"Test": ["-re", "-f", "lavfi", "-i", "sine=frequency=440"]}
        },
    )
    qtbot.wait(100)
    yield w
    if w.voice_ranges.mic.session:
        w.voice_ranges.mic.stop(True)
        qtbot.waitUntil(lambda: w.voice_ranges.mic.session is None, timeout=7000)
    w.lanes.tiles.pool.waitForDone()


def test_inline_record(editor, qtbot):
    w = editor
    w.seek(40)
    mic = w.voice_ranges.mic
    qtbot.mouseClick(mic.button, Qt.LeftButton)
    assert mic.session
    qtbot.wait(920)
    assert w.t > 40
    qtbot.mouseClick(mic.button, Qt.LeftButton)
    qtbot.waitUntil(lambda: mic.session is None, timeout=8000)
    assert len(w.layers) == 2 and w.layers[-1]["start"] == 40, (
        w.statusBar().currentMessage()
    )
    assert w.layers[-1]["recording"] == "Audio"
    qtbot.mouseClick(mic.button, Qt.LeftButton)
    qtbot.wait(350)
    qtbot.keyClick(w, Qt.Key_Escape)
    qtbot.waitUntil(lambda: mic.session is None, timeout=8000)
    assert len(w.layers) == 2


def test_range(editor, qtbot):
    w = editor
    r = w.voice_ranges
    w.layers.extend([take(0), take(90)])
    w.redraw()
    qtbot.wait(50)
    assert not w.tracks.isRowHidden(2)
    r.combined.trigger()
    assert w.tracks.isRowHidden(2)

    def drag(a, b):
        # Changing the number of visible rows can add or remove the scrollbar.
        qtbot.wait(50)
        x, k, _ = w.lanes.mapping()
        y = w.tracks.visualItemRect(w.tracks.item(1)).center().y()
        view = w.tracks.viewport()
        qtbot.mousePress(view, Qt.LeftButton, pos=QPoint(round(x + k * a), y))
        qtbot.mouseMove(view, QPoint(round(x + k * b), y))
        qtbot.mouseRelease(view, Qt.LeftButton, pos=QPoint(round(x + k * b), y))

    drag(120, 60)
    assert r.selected == (1, 60, 120)
    drag(60, 45)
    assert r.selected == (1, 45, 120)
    r.edit("cut")
    assert [(o["start"], o["length"]) for o in w.layers[1:]] == [(0, 45), (45, 60)]
    r.edit("paste")
    assert sorted((o["start"], o["length"]) for o in w.layers[1:]) == [
        (0, 45),
        (45, 45),
        (90, 30),
        (120, 60),
    ]
    db.validate(w.data)
    w.history(False)
    w.history(False)
    r.combined.trigger()
    r.range.click()
    drag(20, 40)
    r.edit("delete")
    assert [o["length"] for o in w.layers[1:]] == [20, 50, 90]
    assert w.layers[-1]["start"] == 90


def test_right_click_delete(editor, qtbot):
    from PySide6.QtWidgets import QApplication

    w = editor
    w.layers.extend(
        [take(0), take(70), dict(layer("Audio", "Narrator"), narration=True)]
    )
    w.redraw()
    qtbot.wait(60)
    r = w.voice_ranges
    for idx in (1, 3):
        before = w.snapshot()
        w.tracks.scrollToItem(w.tracks.item(idx))
        y = w.tracks.visualItemRect(w.tracks.item(idx)).center().y()
        qtbot.mouseClick(w.tracks.viewport(), Qt.RightButton, pos=QPoint(40, y))
        menu = QApplication.activePopupWidget()
        a = next(a for a in menu.actions() if a.text() == "Delete voice track")
        qtbot.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(a).center())
        assert len(w.layers) == 3
        assert [o["id"] for o in w.layers] == [
            o["id"] for i, o in enumerate(before[0]["slides"][0]["layers"]) if i != idx
        ]
        w.history(False)
        assert w.snapshot() == before
    w.layers[1]["locked"] = True
    r.combined.trigger()
    menu = r.track_menu(1, 80)
    actions = [a for a in menu.actions() if a.text().startswith("Delete voice track")]
    assert len(actions) == 2 and not actions[0].isEnabled()
    actions[1].trigger()
    assert len(w.layers) == 3 and w.layers[1]["locked"] and w.layers[2]["narration"]


def test_export_range(editor):
    import subprocess

    import numpy as np

    from slidestudio.export import export

    w = editor
    w.s["frames"] = 90
    source = w.root / "recordings" / "tones.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "aevalsrc=0.35*sin(2*PI*(300+300*floor(t))*t):s=48000:d=3",
            str(source),
        ],
        check=True,
    )
    original = source.read_bytes()
    capture.insert_segments(w, [[("Audio", source, 0)]], 0, "")
    w.voice_ranges.selected = (1, 30, 60)
    w.voice_ranges.edit("delete")
    out = w.root / "trim.mp4"
    export(w.data, w.root, out, 720)
    samples = np.frombuffer(
        subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(out),
                "-ac",
                "1",
                "-ar",
                "48000",
                "-f",
                "f32le",
                "-",
            ]
        ),
        dtype="<f4",
    )
    assert [
        np.abs(np.fft.rfft(samples[i : i + 24000])).argmax() * 2 for i in (12000, 60000)
    ] == [300, 900]
    assert abs(samples[108000:132000]).max() < 0.001
    assert source.read_bytes() == original


def wheel(w, pos, delta=120, pixels=0):
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication

    view = w.tracks.viewport()
    event = QWheelEvent(
        pos,
        view.mapToGlobal(pos),
        QPoint(0, pixels),
        QPoint(0, delta),
        Qt.NoButton,
        Qt.NoModifier,
        Qt.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(view, event)


@pytest.mark.parametrize("combined", [False, True])
def test_wheel_zoom_and_short_cut(editor, qtbot, combined):
    w = editor
    w.layers.extend([take(0, 180), take(180, 120)])
    w.redraw()
    r = w.voice_ranges
    r.combined.setChecked(combined)
    qtbot.wait(80)
    lanes = w.lanes
    x, k, _ = lanes.mapping()
    view = w.tracks.viewport()
    y = w.tracks.visualItemRect(w.tracks.item(1)).center().y()
    pos = QPoint(round(x + 113 * k), y)
    w.seek(10)
    for n in [2, 4, 8, 16]:
        wheel(w, pos)
        qtbot.wait(20)
        assert lanes.zoom == n
        assert lanes.frame(pos.x()) == 113 and w.t == 10
    x, k, first = lanes.mapping()
    r.range.click()
    a = QPoint(round(x + (110 - first) * k), y)
    b = QPoint(round(x + (116 - first) * k), y)
    qtbot.mousePress(view, Qt.LeftButton, pos=a)
    qtbot.mouseMove(view, b)
    qtbot.mouseRelease(view, Qt.LeftButton, pos=b)
    assert r.selected == (1, 110, 116)
    wheel(w, pos, -120)
    assert lanes.zoom == 8 and r.selected == (1, 110, 116)
    first = lanes.scroll.value()
    r.edit("delete")
    assert lanes.scroll.value() == first
    assert w.layers[1]["length"] == 110 and w.layers[2]["offset"] == 126
    assert w.layers[2]["start"] == 110 and w.layers[2]["length"] == 64
    assert w.layers[3]["start"] == (174 if combined else 180)
    w.history(False)
    assert w.layers[1]["length"] == 180


def test_wheel_limits_and_fine_input(editor, qtbot):
    w = editor
    w.voice_ranges.show_all.setChecked(True)  # Check scrolling the text row, too.
    w.s["frames"] = 108000
    w.layers.append(take(0, 108000))
    w.redraw()
    qtbot.wait(60)
    lanes = w.lanes
    y = w.tracks.visualItemRect(w.tracks.item(1)).center().y()
    x, k, _ = lanes.mapping()
    pos = QPoint(round(x + k * 54000), y)
    wheel(w, QPoint(40, y))
    wheel(w, QPoint(pos.x(), 15))
    assert lanes.zoom == 1
    wheel(w, pos, 60)
    assert lanes.zoom == 1
    wheel(w, pos, 60)
    assert lanes.zoom == 2
    wheel(w, pos, 0, 60)
    assert lanes.zoom == 4
    wheel(w, pos, 120 * 20)
    assert 4 <= lanes.span() <= 8
    wheel(w, pos, -120 * 20)
    assert lanes.zoom == 1 and lanes.scroll.value() == 0


def test_zoomed_waveform_export(editor, qtbot):
    import subprocess

    import numpy as np

    from slidestudio.export import export

    w = editor
    w.s["frames"] = 90
    path = w.root / "recordings" / "short.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "aevalsrc=0.35*sin(2*PI*(300+300*gte(t\\,1)+300*gte(t\\,1.2))*t):s=48000:d=3",
            str(path),
        ],
        check=True,
    )
    capture.insert_segments(w, [[("Audio", path, 0)]], 0, "")
    qtbot.wait(60)
    x, k, _ = w.lanes.mapping()
    y = w.tracks.visualItemRect(w.tracks.item(1)).center().y()
    wheel(w, QPoint(round(x + 33 * k), y), 360)
    cache = w.lanes.tiles.cache
    qtbot.waitUntil(
        lambda: any(
            key[0] == "detail" and data and len(data) == 7200 and max(data) > 5
            for key, data in cache.items()
        ),
        timeout=8000,
    )
    x, k, first = w.lanes.mapping()
    view = w.tracks.viewport()
    a = QPoint(round(x + (30 - first) * k), y)
    b = QPoint(round(x + (36 - first) * k), y)
    qtbot.mousePress(view, Qt.LeftButton, Qt.ShiftModifier, pos=a)
    qtbot.mouseMove(view, b)
    qtbot.mouseRelease(view, Qt.LeftButton, pos=b)
    assert w.voice_ranges.selected == (1, 30, 36)
    w.voice_ranges.edit("cut")
    out = w.root / "trim-short.mp4"
    export(w.data, w.root, out, 720)
    samples = np.frombuffer(
        subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(out),
                "-ac",
                "1",
                "-ar",
                "48000",
                "-f",
                "f32le",
                "-",
            ]
        ),
        dtype="<f4",
    )
    assert [
        np.abs(np.fft.rfft(samples[i : i + 4800])).argmax() * 10 for i in (42240, 48960)
    ] == [300, 900]


def test_audio_only_view(editor):
    w = editor
    r = w.voice_ranges
    assert not r.show_all.isChecked()
    assert w.tracks.isRowHidden(0) and r.empty.isVisible()
    w.layers.extend([layer("Rectangle"), take(0), take(50)])
    w.redraw()
    before = w.snapshot()
    assert not r.empty.isVisible()
    assert [w.tracks.isRowHidden(i) for i in range(4)] == [True, True, False, False]
    r.combined.trigger()
    r.show_all.click()
    assert [w.tracks.isRowHidden(i) for i in range(4)] == [False, False, False, True]
    r.show_all.click()
    assert [w.tracks.isRowHidden(i) for i in range(4)] == [True, True, False, True]
    assert w.snapshot() == before
