from pathlib import Path
import os, subprocess, sys, shutil
import pytest
from PySide6.QtCore import Qt, QPoint, QProcess
from PySide6.QtWidgets import QPushButton, QInputDialog
from slidestudio.studio import Studio
from slidestudio.domain import layer
from slidestudio import models, review, professional, persistence as db
from slidestudio.timeline import trim


@pytest.fixture
def win(tmp_path, qtbot, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    qtbot.addWidget(w)
    w.confirm = lambda: True
    w.error = lambda msg: pytest.fail(str(msg))
    w.show()
    qtbot.waitExposed(w)
    return w


@pytest.mark.parametrize(
    "index,tab",
    list(
        enumerate(
            [
                "Home",
                "Insert",
                "Narrate",
                "Record",
                "Edit",
                "Animate",
                "Review",
                "Publish",
            ]
        )
    ),
)
def test_ribbon(win, qtbot, index, tab):
    qtbot.mouseClick(win.ribbon, Qt.LeftButton, pos=win.ribbon.tabRect(index).center())
    assert win.ribbon.tabText(index) == tab and win.tools.currentIndex() == index
    assert win.tools.currentWidget().findChildren(QPushButton)
    if index in [1, 4, 5]:
        assert win.inspector.currentIndex() == 1


def test_narrow(win, qtbot):
    win.resize(1250, 760)
    qtbot.wait(50)
    assert win.width() <= 1250 and win.height() <= 760
    assert win.canvas.width() > 420 and win.narrator.script.isVisible()


def test_actions(win, qtbot):
    buttons = {b.text(): b for b in win.tools.widget(0).findChildren(QPushButton)}
    qtbot.mouseClick(buttons["New slide"], Qt.LeftButton)
    assert len(win.slides) == 2 and win.i == 1
    qtbot.mouseClick(buttons["Undo"], Qt.LeftButton)
    assert len(win.slides) == 1
    qtbot.mouseClick(buttons["Redo"], Qt.LeftButton)
    assert len(win.slides) == 2


def test_notes(win):
    win.narrator.script.setPlainText("First script")
    win.change("new")
    assert not win.narrator.script.toPlainText()
    win.narrator.script.setPlainText("Second")
    win.nav.setCurrentRow(0)
    assert win.narrator.script.toPlainText() == "First script"
    assert win.slides[1]["notes"] == "Second"


@pytest.mark.skipif(os.getenv("TEST_AI") != "1", reason="Kokoro weights needed")
def test_panel_voice(win, qtbot):
    win.narrator.script.setPlainText("Welcome to the lecture.")
    win.narrator.voice.setCurrentIndex(win.narrator.voice.findText("af_heart", Qt.MatchEndsWith))
    button = next(
        b
        for b in win.narrator.findChildren(QPushButton)
        if b.text() == "Generate narration"
    )
    qtbot.mouseClick(button, Qt.LeftButton)
    assert win.obj["narration"] and win.obj["voice"] == "af_heart"
    assert (win.root / win.data["assets"][win.obj["asset"]]["path"]).is_file()
    win.narrator.script.setPlainText("Changed")
    assert "outdated" in win.narrator.stats.text()


@pytest.mark.parametrize("mode", ["left", "move", "right"])
@pytest.mark.parametrize("delta", [-300, -40, -20, -1, 0, 1, 30, 500])
@pytest.mark.parametrize("source", [None, 120])
def test_trim_bounds(mode, delta, source):
    o = dict(layer(), start=30, offset=20, length=60)
    t, n, k = trim(o, mode, delta, 180, source)
    assert t >= 0 and n > 0 and t + n <= 180 and k >= 0
    if source:
        assert k + n <= source
    if mode == "left":
        assert t + n == 90
        if source:
            assert k + n == 80
    if mode == "right":
        assert t == 30 and k == 20
    if mode == "move":
        assert n == 60 and k == 20
    o["locked"] = True
    assert trim(o, mode, delta, 180, source) == (30, 60, 20)


@pytest.mark.parametrize(
    "mode,at,dx,expected",
    [
        ("left", 30, 20, (50, 100)),
        ("right", 150, 20, (30, 140)),
        ("move", 80, 20, (50, 120)),
    ],
)
def test_drag(win, qtbot, mode, at, dx, expected):
    win.voice_ranges.show_all.setChecked(True)
    obj = win.obj
    obj.update(start=30, length=120)
    win.lanes.snap.setChecked(False)
    view = win.tracks.viewport()
    x, k, first = win.lanes.mapping()
    p = QPoint(
        round(x + at * k), win.tracks.visualItemRect(win.tracks.item(0)).center().y()
    )
    qtbot.mousePress(view, Qt.LeftButton, pos=p)
    q = p + QPoint(round(k * dx), 0)
    qtbot.mouseMove(view, q)
    qtbot.mouseRelease(view, Qt.LeftButton, pos=q)
    assert (obj["start"], obj["length"]) == expected
    win.history(False)
    assert win.obj["start"] == 30 and win.obj["length"] == 120


def test_zoom(win):
    win.seek(200)
    win.lanes.magnify(4)
    assert win.lanes.span() == 75
    x, k, t = win.lanes.mapping()
    assert t <= 200 < t + 75 and win.lanes.frame(x + k * 5) == t + 5


@pytest.mark.parametrize(
    "changes,word",
    [
        ({"x": -1}, "outside"),
        ({"length": 500}, "cut off"),
        ({"start": 301}, "starts after"),
        ({"narration": True, "script": "mismatch"}, "script changed"),
    ],
)
def test_jump(win, changes, word):
    win.change("copy")
    win.obj.update(changes)
    win.nav.setCurrentRow(0)
    inspector = professional.Inspection(win)
    item = next(
        inspector.list.item(i)
        for i in range(inspector.list.count())
        if word in inspector.list.item(i).text()
    )
    inspector.jump(item)
    assert win.i == 1 and win.index == 0


def test_deep(win, tmp_path):
    path = tmp_path / "tone.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=d=0.5",
            "-af",
            "volume=6",
            str(path),
        ],
        check=True,
    )
    win.attach(path, 0)
    win.obj["gain"] = 400
    inspector = professional.Inspection(win)
    inspector.scan()
    messages = [inspector.list.item(i).text() for i in range(inspector.list.count())]
    assert any("clipping" in m for m in messages) and any(
        "silence" in m for m in messages
    )
    (win.root / win.data["assets"][win.obj["asset"]]["path"]).unlink()
    assert any(row[2] == "Error" for row in review.inspect(win.data, win.root))


def test_actual_crash(win, tmp_path, monkeypatch):
    code = "from slidestudio import persistence as db, domain as d; import os; p=d.project();p['slides'][0]['notes']='recover me';db.checkpoint(db.draft(),p);os._exit(17)"
    assert subprocess.run([sys.executable, "-c", code]).returncode == 17
    root = db.pending()[0]
    monkeypatch.setattr(QInputDialog, "getItem", lambda *args: (str(root), True))
    professional.recover(win, True)
    assert win.dirty and not win.saved and win.s["notes"] == "recover me"
    db.dismiss(root)
    assert root not in db.pending()


def test_versions(win, tmp_path, monkeypatch):
    win.root = tmp_path / "保存"
    win.saved = True
    assert win.save()
    win.narrator.script.setPlainText("updated")
    assert win.save()
    assert len(db.versions(win.root)) == 1
    monkeypatch.setattr(
        QInputDialog, "getItem", lambda *args: (db.versions(win.root)[0].name, True)
    )
    professional.history(win)
    assert win.dirty and not win.s.get("notes")
    win.history(False)
    assert win.s["notes"] == "updated"


def test_diagnostics(tmp_path):
    text = review.diagnostics(tmp_path)
    assert (
        "ffmpeg" in text
        and "libx264 • available" in text
        and "PySide6" in text
        and "Camera" in text
    )


def test_no_tools(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "")
    assert "ffmpeg • missing" in review.diagnostics(tmp_path)


@pytest.mark.skipif(os.getenv("TEST_AI") != "1", reason="AI runtime required")
@pytest.mark.parametrize("name", models.GROUPS)
def test_manager(win, name, qtbot):
    manager = professional.Manager(win)
    with qtbot.waitSignal(manager.proc.finished, timeout=30000):
        manager.start(name, True)
    assert manager.proc.exitCode() == 0 and "verified" in manager.log.toPlainText()


def test_hash_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(models, "root", tmp_path)
    (tmp_path / "mini.onnx").write_bytes(b"unexpected")
    with pytest.raises(ValueError):
        models.fetch("MiniLM")
    assert (tmp_path / "mini.onnx").read_bytes() == b"unexpected"


def test_launch():
    p = subprocess.run(
        [sys.executable, "-m", "slidestudio", "--smoke-test"],
        capture_output=True,
        text=True,
        timeout=25,
    )
    assert p.returncode == 0 and "ready" in p.stdout


def test_automatic_checkpoint(win, qtbot):
    win.narrator.script.setPlainText("Draft")
    win.timer.start(50)
    qtbot.waitUntil(lambda: win.root in db.pending(), timeout=3000)
    assert db.read(win.root / "recovery/latest.json")["slides"][0]["notes"] == "Draft"
    win.timer.stop()


def test_snap_edge(win, qtbot):
    win.voice_ranges.show_all.setChecked(True)
    win.obj.update(start=30, length=120)
    win.layers.append(dict(layer(), start=180, length=90))
    win.sync(0)
    view = win.tracks.viewport()
    x, k, first = win.lanes.mapping()
    p = QPoint(
        round(x + 150 * k), win.tracks.visualItemRect(win.tracks.item(0)).center().y()
    )
    q = QPoint(round(x + 180 * k) - 3, p.y())
    qtbot.mousePress(view, Qt.LeftButton, pos=p)
    qtbot.mouseMove(view, q)
    qtbot.mouseRelease(view, Qt.LeftButton, pos=q)
    assert win.layers[0]["length"] == 150


def test_semester(win, tmp_path):
    from slidestudio.domain import duplicate

    win.data["slides"] = [duplicate(win.s) for i in range(500)]
    win.refresh()
    win.nav.setCurrentRow(499)
    win.narrator.script.setPlainText("Last page")
    win.root = tmp_path / "large"
    win.saved = True
    assert win.save()
    win.reset(db.read(win.root / "manifest.json"), win.root, True)
    assert len(win.slides) == 500 and win.slides[-1]["notes"] == "Last page"


def test_diagnostic_worker(win):
    result = []
    professional.run(
        win,
        dict(mode="diagnostics", folder_path=str(win.root)),
        lambda text, _: result.append(text),
    )
    assert "Synthetic H.264/AAC encode • passed" in result[0]


def test_worker_offline():
    code = """from slidestudio.offline import offline
import socket
offline()
for f in (socket.AF_INET,socket.AF_INET6):
 try: socket.socket(f)
 except PermissionError:continue
 raise AssertionError('IP socket unexpectedly allowed')
"""
    subprocess.run([sys.executable, "-c", code], check=True)


def test_workspace_and_layouts(win, qtbot):
    menus = [a for a in win.menuBar().actions() if a.text() == "Workspace"]
    assert len(menus) == 1
    labels = [a.text() for a in menus[0].menu().actions()]
    assert "Detach timeline" in labels and "Save layout" in labels
    assert labels.count("Timeline") == 1
    win.s["bg"] = "#161e3b"
    qtbot.mouseClick(win.add_slide_button, Qt.LeftButton)
    assert win.i == 1 and len(win.layers) == 2
    assert win.layers[0]["color"] == "#ffffff"
    for action, count in zip(win.slide_layouts.actions(), (2, 2, 3, 1, 0)):
        action.trigger()
        assert len(win.layers) == count
        db.validate(win.data)
        win.history(False)
        assert win.i == 1


def test_inline_template(win, qtbot):
    from slidestudio import welcome
    welcome.template(win, False, "Engineering")
    win.nav.setCurrentRow(2)
    qtbot.wait(60)
    def click(o):
        p = win.canvas.origin + QPoint(o["x"]+55, o["y"]+60) * win.canvas.scale
        qtbot.mouseDClick(win.canvas, Qt.LeftButton, pos=p.toPoint())
        return win.canvas.editor
    edit = click(win.layers[2])
    qtbot.keyClicks(edit, "New simulation")
    qtbot.keyClick(edit, Qt.Key_Return, Qt.ControlModifier)
    assert win.s["title"] == win.layers[2]["text"] == "New simulation"
    win.history(False)
    assert win.s["title"] == "Simulation"
    edit = click(win.layers[3])
    qtbot.keyClicks(edit, "discard")
    qtbot.keyClick(edit, Qt.Key_Escape)
    assert win.layers[3]["text"] == "Add your main point here"
    edit = click(win.layers[3])
    qtbot.keyClicks(edit, "First")
    qtbot.keyClick(edit, Qt.Key_Return)
    qtbot.keyClicks(edit, "Second")
    qtbot.mouseClick(win.add_slide_button, Qt.LeftButton)
    assert win.slides[2]["layers"][3]["text"] == "First\nSecond"
    assert win.i == 3 and len(win.slides) == 5
