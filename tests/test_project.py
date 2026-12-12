from slidestudio.ui import Editor
from slidestudio import persistence as db
import pytest


def test_restart(qtbot, tmp_path):
    w = Editor()
    qtbot.addWidget(w)
    w.show()
    for i in range(4):
        w.change("copy")
        w.fields["x"].setValue(i)
    w.change("up")
    w.root = tmp_path / "東京 lecture"
    w.saved = True
    w.backup()
    assert db.read(w.root / "recovery/latest.json") == w.data
    assert w.save()
    v = Editor()
    qtbot.addWidget(v)
    v.reset(db.read(w.root / "manifest.json"), w.root, True)
    assert [s["layers"][0]["x"] for s in v.slides] == [140, 0, 1, 3, 2]
    v.data["slides"].append(v.s)
    with pytest.raises(ValueError):
        db.validate(v.data)


def test_atomic(tmp_path, monkeypatch):
    from slidestudio.domain import project

    path = tmp_path / "manifest.json"
    d = project()
    db.write(path, d)

    def fail(*args):
        raise OSError("interrupted")

    monkeypatch.setattr(db.os, "replace", fail)
    with pytest.raises(OSError):
        db.write(path, project())
    assert db.read(path) == d
    d["assets"]["bad"] = dict(path="../outside")
    with pytest.raises(ValueError):
        db.validate(d)
