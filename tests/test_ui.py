from slidestudio.ui import Editor


def test_navigation(qtbot):
    w = Editor()
    qtbot.addWidget(w)
    w.show()
    w.change("copy")
    w.s["layers"][0]["x"] = 1
    w.nav.setCurrentRow(0)
    assert w.s["layers"][0]["x"] == 140
    w.change("down")
    assert w.i == 1
    w.change("remove")
    assert len(w.slides) == 1
    w.dirty = False
