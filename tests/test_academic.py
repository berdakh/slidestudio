from pathlib import Path
import subprocess, shutil, os
from xml.etree import ElementTree as ET
from zipfile import ZipFile
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QInputDialog
from slidestudio import academic as ac, course, latex, semester, persistence as db
from slidestudio.studio import Studio


@pytest.fixture
def plan(tmp_path):
    d = ac.new()
    d.update(start="2027-01-11", name="Signal & data")
    item = ac.add(tmp_path, d, 3, "EEG <workshop>")
    dest = ac.folder(tmp_path, item)
    data = db.read(dest / "manifest.json")
    data["slides"][0]["notes"] = "A periodic oscillation repeats after one period."
    db.write(dest / "manifest.json", data)
    d["questions"] = ac.questions(tmp_path, item)
    return d, item, dest


def test_portable(plan, tmp_path):
    d, item, dest = plan
    ac.save(tmp_path, d)
    assert ac.starts(d, 3) == "2027-01-25"
    assert (
        ac.read(tmp_path) == d
        and str(tmp_path) not in (tmp_path / "course.json").read_text()
    )
    with pytest.raises(ValueError):
        ac.add(tmp_path, d, 53, "Invalid")
    with pytest.raises(ValueError):
        ac.folder(tmp_path, {"id": "../escape"})


@pytest.mark.parametrize("layout", list(ac.LAYOUTS))
def test_layout(layout):
    d = dict(ac.new(), layout=layout, theme="Paper")
    p = ac.lesson(d, "Welcome")
    db.validate(p)
    assert [s["title"] for s in p["slides"][1:]] == ac.LAYOUTS[layout]
    assert p["slides"][0]["bg"] == ac.THEMES["Paper"][0]


def test_approval(plan):
    d, item, dest = plan
    assert "____" in d["questions"][0]["prompt"]
    with pytest.raises(ValueError):
        ac.quiz(d)
    d["questions"][0].update(approved=True, answer="x & y")
    q = ET.fromstring(ac.quiz(d))
    assert len(q) == 1 and q.findtext("question/answer/text") == "x & y"
    assert q.find("question/answer").get("fraction") == "100"


def test_scorm(plan, tmp_path):
    d, item, dest = plan
    d["questions"][0].update(answer="secret answer", approved=True)
    out = tmp_path / "student.zip"
    with pytest.raises(ValueError):
        ac.package(tmp_path, d, out)
    assert not out.exists()
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=s=160x90:d=0.4",
            "-c:v",
            "libx264",
            str(dest / "lecture.mp4"),
        ],
        check=True,
    )
    ac.package(tmp_path, d, out)
    with ZipFile(out) as z:
        assert z.testzip() is None
        xml = ET.fromstring(z.read("imsmanifest.xml"))
        for f in xml.findall(".//{*}file"):
            assert f.get("href") in z.namelist()
        assert b"&lt;workshop&gt;" in z.read("lesson-001/index.html")
        assert not any(b"secret answer" in z.read(k) for k in z.namelist())


@pytest.mark.parametrize(
    "name",
    [
        "Gaussian pulse",
        "Exponential decay",
        "Amplitude modulation",
        "Chirp",
        "Square wave",
        "Logistic growth",
    ],
)
def test_signals(name):
    title, layers = course.diagram(name, 90)
    pts = layers[-1]["points"]
    assert title == name and len(pts) == 481 and max(t for t, x, y in pts) == 89
    assert len({y for t, x, y in pts}) >= 2


def test_manager(qtbot, monkeypatch, plan, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "env"))
    d, _, _ = plan
    d["questions"] = []
    ac.save(tmp_path, d)
    w = Studio()
    qtbot.addWidget(w)
    w.show()
    m = semester.Manager(w)
    qtbot.addWidget(m)
    m.open_root(tmp_path)
    m.show()
    m.listing.setCurrentItem(m.listing.topLevelItem(0))
    m.draft()
    assert m.table.rowCount() > 0 and m.tabs.currentIndex() == 1
    m.table.item(0, 0).setCheckState(Qt.Checked)
    m.save()
    assert ac.read(tmp_path)["questions"][0]["approved"]
    assert "Courses" in w.commands and "LaTeX" in w.commands


def test_tex_validation(tmp_path):
    for bad in [r"\input{document}", r"\include{a}", "a" * 610]:
        with pytest.raises(ValueError):
            latex.render(tmp_path, bad)


@pytest.mark.skipif(not os.getenv("TEST_LATEX"), reason="Optional TeX Live")
def test_real_latex(tmp_path, qtbot, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    qtbot.addWidget(w)
    w.show()
    w.confirm = lambda: True
    w.error = lambda msg: pytest.fail(str(msg))
    formula = r"X_k=\sum_{n=0}^{N-1} x_n e^{-i 2\pi k n/N}"
    monkeypatch.setattr("slidestudio.slide_controls.equation_editor", lambda *a, **k: (formula, True))
    w.commands["LaTeX"].trigger()
    assert w.obj["formula"] == formula and w.obj["latex"]
    assert db.check_assets(w.root, w.data) == 1


def test_signal_picker(qtbot, monkeypatch, tmp_path):
    from slidestudio.ai_studio import StudioDialog

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    qtbot.addWidget(w)
    w.confirm = lambda: True
    d = StudioDialog(w)
    qtbot.addWidget(d)
    d.prompt.clear()
    d.signal.setCurrentText("Chirp")
    d.diagram()
    assert w.s["title"] == "Chirp"
