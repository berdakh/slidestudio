import pytest
from pathlib import Path
from PySide6.QtWidgets import QPushButton
from slidestudio.studio import Studio
from slidestudio import welcome as ui, persistence as db
from slidestudio.design import Tool


@pytest.fixture
def editor(monkeypatch, tmp_path, qtbot):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    qtbot.addWidget(w)
    w.confirm = lambda: True
    w.show()
    return w


def test_ribbon_art(editor):
    for i in range(8):
        buttons = editor.tools.widget(i).findChildren(Tool)
        assert buttons and all(not b.icon().isNull() and b.toolTip() for b in buttons)


@pytest.mark.parametrize("science", [True, False])
def test_template(editor, science):
    ui.template(editor, science)
    db.validate(editor.data)
    assert len(editor.slides) == 4 and editor.dirty and not editor.saved
    assert len({s["id"] for s in editor.slides}) == 4


def test_dashboard(editor, tmp_path):
    p = tmp_path / "Lecture 1"
    p.mkdir()
    m = p / "manifest.json"
    db.write(m, editor.data)
    editor.open_path(m)
    before = m.read_bytes()
    d = ui.Start(editor)
    assert d.items.count() == 1 and ui.thumbnail(str(p)).is_file()
    d.pin.click()
    assert ui.Start(editor).pin.text() == "Unpin"
    d.search.setText("other")
    assert not d.open.isEnabled()
    d.search.clear()
    d.remove.click()
    assert (
        ui.Start(editor).items.count() == 0
        and m.read_bytes() == before
        and not ui.thumbnail(str(p)).exists()
    )


def test_example(editor, example_root):
    folder = example_root("signal-example")
    ui.example(editor, folder)
    assert editor.root != folder and editor.dirty and not editor.saved
    db.check_assets(editor.root, editor.data)
    assert len(editor.slides) == 3


def test_persist_theme(editor, qtbot):
    next(b for b in editor.findChildren(QPushButton) if b.text() == "Light mode").click()
    w = Studio()
    qtbot.addWidget(w)
    assert not w.dark and all(not b.dark for b in w.tools.findChildren(Tool))


def test_recent_cancel(editor, tmp_path):
    p = tmp_path / "Recent"
    p.mkdir()
    db.write(p / "manifest.json", editor.data)
    ui.remember(p)
    old = editor.root
    editor.confirm = lambda: False
    ui.Start(editor).open_selected()
    assert editor.root == old
