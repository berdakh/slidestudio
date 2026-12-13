import json, subprocess, sys, wave, zipfile
from copy import deepcopy
from itertools import product
import numpy as np
import pytest
from slidestudio import (
    domain,
    editing,
    lab,
    projects,
    persistence as db,
    speech,
    teaching,
    publishing,
    decks,
    mixer,
    tools,
)


@pytest.mark.parametrize(
    "source,spoken",
    [
        ("0", "zero"),
        ("11", "eleven"),
        ("19", "nineteen"),
        ("20", "twenty"),
        ("42", "forty two"),
        ("100", "one hundred"),
        ("101", "one hundred one"),
        ("256", "two hundred fifty six"),
        ("1,024", "one thousand twenty four"),
        ("1,000,000", "one million"),
        ("−3", "minus three"),
        ("-0.05", "minus zero point zero five"),
        ("100.00", "one hundred"),
        ("8–12 Hz", "eight to twelve hertz"),
        ("3.2kHz", "three point two kilohertz"),
        ("95% CI", "ninety five percent confidence interval"),
        ("x^2", "x squared"),
        ("EEG", "E E G"),
        ("fMRI", "functional M R I"),
        ("CNN", "C N N"),
        ("5 μV", "five microvolts"),
        ("10µV", "ten microvolts"),
        ("20 ms", "twenty milliseconds"),
        ("4 mm", "four millimeters"),
        ("7 kg", "seven kilograms"),
        ("2 MHz", "two megahertz"),
        ("2 mV.", "two millivolts."),
    ],
)
def test_spoken(source, spoken):
    assert speech.academic(source) == spoken


@pytest.mark.parametrize("name", lab.EXAMPLES)
def test_figures(name, tmp_path):
    s = lab.create(name, 12)
    data = dict(domain.project(), slides=[s])
    db.write(tmp_path / "manifest.json", data)
    assert db.read(tmp_path / "manifest.json") == data
    traces = [o["points"] for o in s["layers"] if o.get("points")]
    assert len(traces) == 4
    for points in traces:
        assert [p[0] for p in points] == sorted(p[0] for p in points)
        assert all(
            0 <= t < 360 and 0 <= x < 1920 and 0 <= y < 1080 for t, x, y in points
        )


@pytest.mark.parametrize("f", [1, 2, 4, 7, 8, 9, 10, 11, 12, 13, 50, 100])
def test_ideal_band(f):
    x = np.sin(2 * np.pi * f * np.arange(256) / 256)
    hz, spec, mask, out = lab.bandpass(x, 256, 8, 12)
    assert hz[spec.argmax()] == f
    assert np.allclose(out, x if 8 <= f <= 12 else 0, atol=1e-10)


@pytest.mark.parametrize(
    "low,high", [(0, 10), (-1, 3), (20, 10), (10, 10), (10, 128), (2, 200)]
)
def test_band_bounds(low, high):
    with pytest.raises(ValueError):
        lab.bandpass(np.zeros(64), 256, low, high)


@pytest.mark.parametrize(
    "values",
    [
        np.arange(15),
        np.zeros((2, 4, 3)),
        np.full(16, np.nan),
        np.full(16, np.inf),
        np.array([{}] * 16),
        np.full(16, 1j),
    ],
)
def test_invalid_array(values, tmp_path):
    path = tmp_path / "data.npy"
    np.save(path, values)
    with pytest.raises(ValueError):
        lab.load(path)


@pytest.mark.parametrize("fmt", ["npy", "csv", "header"])
def test_import(fmt, tmp_path):
    x = np.arange(64).reshape(-1, 2)
    p = tmp_path / ("data." + fmt)
    if fmt == "npy":
        np.save(p, x)
    else:
        np.savetxt(
            p, x, delimiter=",", header="a,b" if fmt == "header" else "", comments=""
        )
    assert np.array_equal(lab.load(p, 2), x[:, 1])
    with pytest.raises(ValueError):
        lab.load(p, 3)
    assert lab.create("Signal", path=p, channel=2)["analysis"]["samples"] == 32


@pytest.mark.parametrize(
    "curve,x",
    [("Linear", 16), ("Smooth", 10), ("Ease in", 4), ("Ease out", 28), ("Hold", 0)],
)
def test_curves(curve, x):
    o = dict(domain.layer(), curve=curve, start=8, offset=2)
    o["keys"] = [dict(o, time=t, x=t, opacity=100) for t in (0, 64)]
    assert editing.evaluate(o, 22)["x"] == x
    assert editing.evaluate(o, 70)["x"] == 64


@pytest.mark.parametrize("task", teaching.TASKS)
def test_instructions(task):
    text = teaching.prompt(task, "Graduate students", "French")
    assert all(
        s in text
        for s in ("French", "Graduate students", teaching.TASKS[task], "review")
    )


@pytest.mark.parametrize(
    "gate,compress,eq",
    list(product([False, True], [False, True], [[0, 0, 0], [4, -3, 2]])),
)
def test_mix(tmp_path, gate, compress, eq):
    src = tmp_path / "source.wav"
    with wave.open(str(src), "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", "NONE"))
        w.writeframes((np.sin(np.arange(12000) * 0.2) * 15000).astype("<i2").tobytes())
    original = src.read_bytes()
    results = mixer.process(
        tmp_path, [dict(path=str(src), eq=eq, gate=gate, compress=compress)]
    )
    assert src.read_bytes() == original
    if gate or compress or any(eq):
        assert results[0][2]["audio"]
        with wave.open(str(tmp_path / results[0][1])) as w:
            assert w.getnframes() == 12000
    else:
        assert not results


def test_repair(tmp_path):
    root = tmp_path / "project"
    search = tmp_path / "source"
    search.mkdir()
    path = search / "x.wav"
    path.write_bytes(b"original")
    data = domain.project()
    key = db.ingest(root, path, data, {})
    db.ingest(root, path, data, {})
    data["slides"][0]["layers"].append(dict(domain.layer("Audio"), asset=key))
    (root / data["assets"][key]["path"]).unlink()
    path.write_bytes(b"unrelated")
    assert projects.relink(data, root, search) == [0, 1]
    (search / "renamed").write_bytes(b"original")
    assert projects.relink(data, root, search) == [1, 0]
    p = tmp_path / "portable.zip"
    projects.portable(data, root, p)
    with zipfile.ZipFile(p) as z:
        assert len(z.namelist()) == 2
        assert list(json.loads(z.read("manifest.json"))["assets"]) == [key]
    with pytest.raises(FileExistsError):
        projects.portable(data, root, p)


def test_crash(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    code = """import os,sys
from pathlib import Path
from slidestudio import persistence,domain
persistence.checkpoint(Path(sys.argv[1]),dict(domain.project(),title='Unsaved'))
os._exit(47)"""
    assert subprocess.run([sys.executable, "-c", code, str(tmp_path)]).returncode == 47
    assert db.recoverable(tmp_path)[1]["title"] == "Unsaved"


def test_layout():
    data = domain.project()
    s = data["slides"][0]
    s["layers"] += [domain.layer(), domain.layer(), dict(domain.layer(), master=True)]
    decks.layout(s, "Two columns")
    assert s["layers"][1]["x"] < s["layers"][2]["x"]
    data["slides"].append(domain.slide())
    old = deepcopy(data)
    decks.apply_master(data, s)
    db.validate(data)
    assert "layers" in projects.diff(old, data)[0]


def test_office(tmp_path, qapp):
    from pptx import Presentation
    from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE as A
    from pptx.util import Inches as I

    p = Presentation()
    page = p.slides.add_slide(p.slide_layouts[6])
    for i, name in enumerate([A.OVAL, A.RECTANGLE, A.ROUNDED_RECTANGLE]):
        page.shapes.add_shape(name, I(i), I(1), I(1), I(1))
    t = page.shapes.add_table(2, 2, I(1), I(3), I(4), I(2)).table
    t.cell(0, 0).merge(t.cell(0, 1))
    t.cell(0, 0).text = "Results"
    p.save(tmp_path / "test.pptx")
    tools.deck(tmp_path, tmp_path / "test.pptx", True)
    objects = db.read(tmp_path / "manifest.json")["slides"][0]["layers"]
    assert sum(o["kind"] == "Ellipse" for o in objects) == 1
    assert sum(o["kind"] == "Rectangle" for o in objects) == 5
    assert any(o["text"] == "Results" for o in objects)


def test_delivery(tmp_path):
    d = dict(
        domain.project(), slides=[dict(domain.slide(), title=str(i)) for i in range(5)]
    )
    out = publishing.delivery(d, tmp_path, "../../lecture")
    assert out.parent == tmp_path
    assert len((out / "youtube.txt").read_text().splitlines()) == 5
    assert publishing.delivery(d, tmp_path, "../../lecture") != out


def test_mirror(qtbot, monkeypatch):
    from slidestudio import capture
    from slidestudio.studio import Studio
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import QInputDialog

    w = Studio()
    qtbot.addWidget(w)
    w.confirm = lambda: True
    panel = capture.Recorder(w, dict(Screen=[], Audio=[], System=[], Camera=[]))
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a: (a[3][0], True))
    panel.camera.setPixmap(QPixmap(200, 120))
    panel.mirror_camera.setChecked(True)
    capture.audience(panel)
    assert panel.audience.isVisible() and not panel.audience.grab().isNull()
    capture.audience(panel)
    assert not panel.audience.isVisible()
    panel.reject()


def test_lab_timing():
    from slidestudio.production import decorate

    s = lab.create(lab.EXAMPLES[0])
    clip = dict(domain.layer("Audio"), length=300)
    decorate(
        s,
        clip,
        dict(
            script="One. Two. Three. Four.",
            times=[[0, 8000], [8000, 16000], [16000, 24000], [24000, 40000]],
            anchors=[],
            picks=[],
        ),
        False,
        False,
    )
    assert [o["points"][-1][0] for o in s["layers"] if "lab_panel" in o] == [
        10,
        20,
        30,
        50,
    ]
