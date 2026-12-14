from pathlib import Path
import os, subprocess, sys, json
import pytest
from PySide6.QtCore import Qt, QPoint, QPointF
from slidestudio.studio import Studio
from slidestudio import editing, media, domain
from slidestudio.handles import corners
from slidestudio.strips import wave


@pytest.fixture
def w(monkeypatch, tmp_path, qtbot):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    s = Studio()
    qtbot.addWidget(s)
    s.confirm = lambda: True
    s.show()
    s.resize(1500, 960)
    s.layers[0].update(kind="Rectangle", x=240, y=200, w=400, h=240)
    s.refresh()
    qtbot.waitExposed(s)
    qtbot.wait(50)
    return s


def point(w, x, y):
    return (w.canvas.origin + QPointF(x, y) * w.canvas.scale).toPoint()


def drag(bot, c, a, b, mods=Qt.NoModifier):
    bot.mousePress(c, Qt.LeftButton, mods, pos=a)
    bot.mouseMove(c, b, delay=15)
    bot.mouseRelease(c, Qt.LeftButton, mods, pos=b)


def test_resize_and_undo(w, qtbot):
    drag(qtbot, w.canvas, point(w, 640, 440), point(w, 820, 520))
    assert abs(w.obj["w"] - 580) < 4 and abs(w.obj["h"] - 320) < 4
    w.history(False)
    assert w.obj["w"] == 400


def test_rotate_and_hit(w, qtbot):
    pt = corners(w.obj, 0, w.canvas.scale)[-1]
    drag(qtbot, w.canvas, point(w, pt.x(), pt.y()), point(w, 720, 320))
    assert abs(w.obj["rotation"] - 90) < 2
    qtbot.mouseClick(w.canvas, Qt.LeftButton, pos=point(w, 440, 480))
    assert w.index == 0


def test_center_snap(w, qtbot):
    qtbot.mousePress(w.canvas, Qt.LeftButton, pos=point(w, 440, 320))
    qtbot.mouseMove(w.canvas, point(w, 965, 545), delay=15)
    assert len(w.handles.guides) == 2 and w.obj["x"] == 760 and w.obj["y"] == 420
    qtbot.mouseRelease(w.canvas, Qt.LeftButton, pos=point(w, 965, 545))
    assert not w.handles.guides


def test_multi(w, qtbot):
    w.layers.append(dict(domain.layer("Ellipse"), x=1200, y=200, w=200, h=200))
    w.refresh()
    qtbot.mouseClick(w.canvas, Qt.LeftButton, Qt.ShiftModifier, pos=point(w, 440, 320))
    assert len(w.handles.ids) == 2
    drag(qtbot, w.canvas, point(w, 440, 320), point(w, 540, 385))
    assert w.layers[1]["x"] - w.layers[0]["x"] == 960 and w.layers[0]["x"] > 320
    w.history(False)
    assert [o["x"] for o in w.layers] == [240, 1200]


@pytest.fixture
def clip(w, tmp_path):
    w.voice_ranges.show_all.setChecked(True)
    p = tmp_path / "Signals.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x180:rate=30:duration=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=600:duration=3",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(p),
        ],
        check=True,
    )
    w.attach(p, 0, new_slide=True)
    w.detach_audio()
    return p


def test_strips(w, clip, qtbot):
    cache = w.lanes.tiles.cache
    qtbot.waitUntil(
        lambda: (
            len([v for k, v in cache.items() if k[0] == "image" and v is not None]) >= 3
        ),
        timeout=10000,
    )
    imgs = [v for k, v in cache.items() if k[0] == "image" and v is not None]
    assert imgs[0].width() == 96 and any(v != imgs[0] for v in imgs[1:])
    assert len(cache) <= 256


def test_wave(w, clip, qtbot):
    cache = w.lanes.tiles.cache
    qtbot.waitUntil(
        lambda: any(k[0] == "wave" and v and max(v) > 5 for k, v in cache.items()),
        timeout=10000,
    )
    assert 350 <= len(wave(clip, 0)) <= 370 and max(wave(clip, 0, True)) > 5


def test_mixer(w, clip, qtbot):
    x = w.lanes.mapping()[0]
    view = w.tracks.viewport()

    def click(n):
        r = w.tracks.visualItemRect(w.tracks.item(1))
        qtbot.mouseClick(
            view, Qt.LeftButton, pos=QPoint(x - 73 + n * 26, r.center().y())
        )

    o = w.layers[1]
    meta = w.data["assets"][o["asset"]]
    click(0)
    assert o["locked"]
    click(1)
    assert not o["mute"]
    click(0)
    click(1)
    assert not media.audible(o, meta)
    click(2)
    assert (
        o["solo"] and media.audible(o, meta) and not editing.allowed(w.s, w.layers[0])
    )
    click(2)
    assert not o["solo"]


def test_key_drag(w, qtbot):
    w.voice_ranges.show_all.setChecked(True)
    o = w.obj
    o["offset"] = 8
    view = w.tracks.viewport()
    x, k, _ = w.lanes.mapping()
    pos = lambda t: QPoint(
        round(x + t * k), w.tracks.visualItemRect(w.tracks.item(0)).top() + 11
    )
    qtbot.mouseDClick(view, Qt.LeftButton, pos=pos(32))
    assert o["keys"][0]["time"] == 40
    editing.add_key(o, 100)
    drag(qtbot, view, pos(32), pos(135))
    assert [v["time"] for v in o["keys"]] == [107, 108]
    w.history(False)
    assert w.obj["keys"][0]["time"] == 40


def test_canvas_key(w, qtbot):
    o = w.obj
    editing.add_key(o, 0)
    editing.add_key(o, 100)
    w.seek(50)
    drag(qtbot, w.canvas, point(w, 440, 320), point(w, 560, 385))
    assert [v["time"] for v in o["keys"]] == [0, 50, 100]
    assert editing.evaluate(o, 50)["x"] > 330 and editing.evaluate(o, 100)["x"] == 240


def test_two_displays(tmp_path):
    path = tmp_path / "screens.json"
    path.write_text(
        json.dumps(
            {
                "screens": [
                    dict(
                        name=name,
                        x=i * 1400,
                        y=0,
                        width=1400,
                        height=900,
                        logicalDpi=96,
                        logicalBaseDpi=96,
                        dpr=1,
                    )
                    for i, name in enumerate(["Editor", "Mixer"])
                ]
            }
        )
    )
    subprocess.run(
        [
            sys.executable,
            "-c",
            """from slidestudio.studio import Studio,QApplication
a=QApplication([]);w=Studio();w.show();a.processEvents()
dock=w.timeline_dock
assert len(w.display_menu.actions())==2
w.display_menu.actions()[1].trigger();a.processEvents()
assert dock.isFloating() and dock.screen().name()=="Mixer"
w.display_menu.actions()[0].trigger();a.processEvents()
assert dock.screen().name()=="Editor"
w.float_action.trigger();a.processEvents()
assert not dock.isFloating() and dock.isVisible()
w.close()""",
        ],
        env=dict(
            os.environ,
            QT_QPA_PLATFORM="offscreen:configfile=" + str(path),
            XDG_STATE_HOME=str(tmp_path),
        ),
        check=True,
        timeout=20,
    )
