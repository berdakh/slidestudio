from pathlib import Path
import os, wave
from copy import deepcopy
import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QTreeWidget
from slidestudio import course, domain, persistence as db, ai_studio, production as prod
from slidestudio.studio import Studio


@pytest.fixture
def ui(qtbot, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    w = Studio()
    qtbot.addWidget(w)
    w.show()
    w.confirm = lambda: True
    d = ai_studio.StudioDialog(w)
    qtbot.addWidget(d)
    d.show()
    d.output.setText(str(tmp_path))
    return d


def test_queue(ui, tmp_path):
    assert ui.tree.topLevelItemCount() == 1
    ui.add("two.pdf")
    ui.add("two.pdf")
    assert ui.tree.topLevelItemCount() == 2
    ui.remove()
    assert ui.tree.topLevelItemCount() == 1
    ui.voice.setCurrentIndex(3)
    assert ui.narrator.currentIndex() == 3
    ui.terms.setPlainText("EEG = my pronunciation")
    ui.starter()
    ui.starter()
    assert ui.settings()["terms"].count("EEG =") == 1
    ui.apply()
    assert "BCI" in ui.w.data["speech"]["terms"]


@pytest.mark.parametrize("command", ["AI Studio", "Lecture Director"])
def test_open_course_from_editor(qtbot, monkeypatch, tmp_path, command):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    w = Studio()
    qtbot.addWidget(w)
    w.show()
    selection_visibility = []
    select = QTreeWidget.setCurrentItem

    def record_selection(tree, item):
        selection_visibility.append(tree.isVisible())
        if tree.isVisible():
            select(tree, item)

    monkeypatch.setattr(QTreeWidget, "setCurrentItem", record_selection)
    opened = []

    def inspect():
        dialog = QApplication.activeModalWidget()
        if isinstance(dialog, ai_studio.StudioDialog):
            row = dialog.tree.currentItem()
            if row is not None:
                opened.append((row.text(1), dialog.moodle.isChecked()))
            dialog.reject()

    QTimer.singleShot(80, inspect)
    w.commands[command].trigger()
    assert selection_visibility == [True]
    assert opened == [("Open editor", command == "Lecture Director")]


def test_preview(ui, monkeypatch):
    seen = []
    monkeypatch.setattr(
        ai_studio.production_ui, "preview", lambda *args: seen.append(args)
    )
    ui.narrator.setCurrentIndex(ui.narrator.findText("Spanish • ef_dora"))
    ui.speed.setValue(1.2)
    ui.preview()
    assert seen[0][1] == "ef_dora" and seen[0][2]["speed"] == 1.2


def test_secondary(ui, monkeypatch):
    monkeypatch.setattr(ai_studio.models, "available", lambda n: True)
    seen = []
    monkeypatch.setattr(ai_studio, "run", lambda w, r, f: seen.append(r))
    ui.extra.setCurrentIndex(ui.extra.findText("Spanish • ef_dora"))
    ui.build()
    assert (
        seen[0]["voices"] == ["af_heart", "ef_dora"] and seen[0]["captions"] == "script"
    )


def test_whisper(monkeypatch):
    monkeypatch.setattr(
        course.ai, "transcribe", lambda *a: [[0, 20, "First"], [15, 50, "Second"]]
    )
    s = domain.slide()
    course.whisper_cues(s, dict(length=40), "x", "small")
    assert [(o["start"], o["length"]) for o in s["layers"]] == [(0, 20), (20, 20)]


@pytest.mark.parametrize(
    "name", ["Damped oscillation", "Periodic signal", "Superposition"]
)
def test_signal(name, monkeypatch):
    monkeypatch.setattr(course.ai, "animate", lambda *a: name)
    title, layers = course.diagram("command", 60)
    assert title == name and layers[-1]["points"][-1][0] == 59
    assert all(0 <= x <= 1920 and 0 <= y <= 1080 for _, x, y in layers[-1]["points"])


def test_incremental(tmp_path, monkeypatch, qapp):
    d = domain.project()
    d["slides"][0]["notes"] = "Test."
    d["slides"][0]["layers"][0]["deck"] = True
    d["slides"].append(domain.duplicate(d["slides"][0]))

    def voice(text, name, path, **kw):
        with wave.open(str(path), "wb") as f:
            f.setparams((1, 2, 24000, 0, "NONE", "NONE"))
            f.writeframes(bytes(48000))

    monkeypatch.setattr(course.ai, "narrate", voice)

    def build():
        result = course.produce_course(
            tmp_path,
            [dict(path=str(tmp_path / "manifest.json"), data=d)],
            tmp_path,
            ["af_heart"],
            speech_settings={},
            movie=False,
            focus=False,
        )[0]
        assert "error" not in result, result
        return result

    orig = deepcopy(d)
    assert build()["generated"] == [1, 2] and d == orig
    assert build()["reused"] == [1, 2]
    d["slides"][0]["notes"] = "Revised."
    r = build()
    assert r["generated"] == [1] and r["reused"] == [2]
    data = db.read(Path(r["path"]) / "manifest.json")
    assert data["slides"][0]["frames"] == 57
    assert data["slides"][1]["frames"] == 42
    first = next((Path(r["path"]) / "assets").glob("*.wav"))
    first.write_bytes(b"corrupt")
    assert build()["generated"] == [1, 2]


def test_failure_isolation(tmp_path, qapp):
    results = course.produce_course(
        tmp_path,
        [dict(path="missing1.pdf"), dict(path="missing2.pdf")],
        tmp_path,
        ["af_heart"],
        speech_settings={},
    )
    assert len(results) == 2 and all("error" in r for r in results)


@pytest.mark.skipif(os.getenv("TEST_AI") != "1", reason="Kokoro and MiniLM")
def test_live_production(ui):
    ui.w.s["notes"] = "An EEG measures electrical activity."
    ui.starter()
    ui.quality.setCurrentIndex(2)
    ui.build()
    assert ui.results and ui.results[0].get("generated") == [1]
    p = Path(ui.results[0]["path"])
    d = db.read(p / "manifest.json")
    assert db.check_assets(p, d) == 1 and "-->" in (p / "lecture.srt").read_text()
    ui.diagram()
    assert ui.w.s["title"] == "Damped oscillation"
