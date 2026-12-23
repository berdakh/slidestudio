"""Thinking pauses, livelier pitch, the highlighting pointer and the remembered export size."""

import wave

import numpy as np
import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QComboBox, QInputDialog

from slidestudio import ai, authoring, director, domain, expression, natural, pointer, publishing, speech
from slidestudio import production as prod
from slidestudio.domain import layer, slide


@pytest.fixture
def studio(qtbot, monkeypatch, tmp_path):
    from slidestudio.studio import Studio

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    w = Studio()
    qtbot.addWidget(w)
    w.confirm = lambda: True
    w.workspace.remove("export/height")
    yield w
    w.workspace.remove("export/height")


@pytest.fixture
def one_second(monkeypatch):
    """A voice that says every phrase in exactly one second."""
    said = []

    class Voice:
        def create(self, text, **options):
            said.append(text)
            return np.full(24000, 0.25, dtype=np.float32), 24000

    monkeypatch.setattr(ai, "synthesizer", lambda: Voice())
    return said


def test_new_project_defaults():
    prefs = domain.project()["speech"]
    assert domain.project()["narrator_voice"] == "am_echo"
    assert natural.active(prefs) and expression.active(prefs)
    assert speech.gap(prefs, "slide_pause") == 2.0
    assert natural.resolve(prefs)["paragraph_pause"] == 1.2
    assert not expression.active({}) and expression.setting("Standard") == {}


def test_marks_stay_with_their_sentence():
    text = "Water boils here. [think] What happens next? [ask] It evaporates.\nWe go on. [think]\nLast one."
    assert prod.sentences(text) == [
        "Water boils here. [think]", "What happens next? [ask]", "It evaporates.", "We go on. [think]", "Last one.",
    ]
    assert speech.plain("**Heat** rises. [think]").strip() == "Heat rises."
    assert speech.expand("A. [think] B? [ask]", dict(key_pause=1.5)) == "A. [pause 1.5] B? [pause 3.0]"
    assert speech.split_mark("Why? [ask]", {}) == ("Why?", 3.0)
    assert speech.split_mark("Why? [pause 2]", {}) == ("Why? [pause 2]", 0)
    # The written pause replaces the ordinary one before the next paragraph or sentence.
    assert [gap for _, gap in prod.sentence_plan("One. [think]\nTwo.", {})] == [0, 0]
    assert natural.after("One is here now. [think]", "Two is here now.", dict(pacing="Natural")) == 0


def test_thinking_pause_is_outside_the_sentence(tmp_path, one_second):
    page = dict(script="Water boils here. [think] What happens next? [ask] It evaporates.", anchors=[])
    result = prod.produce(tmp_path, [page], "am_echo", dict(key_pause=2.0, ask_pause=3.0), focus=False)[0]
    assert result["times"] == [[0, 24000], [72000, 96000], [168000, 192000]]
    assert one_second == ["Water boils here.", "What happens next?", "It evaporates."]
    with wave.open(str(tmp_path / "Voice-1.wav")) as f:
        samples = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2")
    assert not samples[24000:72000].any() and samples[:24000].all()
    s = slide()
    s["frames"] = 300
    clip = dict(layer("Audio"), length=240)
    prod.decorate(s, clip, result)
    captions = [(o["text"], o["start"], o["length"]) for o in s["layers"] if o.get("caption")]
    assert captions == [("Water boils here.", 0, 30), ("What happens next?", 90, 30), ("It evaporates.", 210, 30)]
    assert "[" not in publishing.subtitles(dict(slides=[s]))


def test_retake_keeps_the_thinking_pause(tmp_path, one_second):
    page = dict(script="One here. [think] Two here.", anchors=[])
    first = prod.produce(tmp_path, [page], "am_echo", {}, focus=False)[0]
    old = dict(script=page["script"], opening="", path=str(tmp_path / "old.wav"), times=first["times"])
    (tmp_path / "Voice-1.wav").rename(tmp_path / "old.wav")
    page.update(old=old, retake=1)
    assert prod.produce(tmp_path, [page], "am_echo", {}, focus=False)[0]["times"] == first["times"]


def test_simple_narration_reads_marks(tmp_path, one_second):
    ai.narrate("One here. [think] Two here.", "am_echo", tmp_path / "a.wav", key_pause=1.0)
    with wave.open(str(tmp_path / "a.wav")) as f:
        assert f.getnframes() == 72000


def tone(path, rate=24000):
    """Two seconds of a buzzing voice that glides between 90 and 130 Hz, then half a second of silence."""
    t = np.arange(2 * rate) / rate
    phase = 2 * np.pi * np.cumsum(110 + 20 * np.sin(2 * np.pi * t)) / rate
    voice = sum(np.sin(k * phase) / k for k in range(1, 12)) * 0.2
    voice = np.concatenate([voice, np.zeros(rate // 2)])
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, rate, 0, "NONE", "NONE"))
        f.writeframes((voice * 32767).astype("<i2").tobytes())


def spread(path):
    import pyworld

    with wave.open(str(path)) as f:
        voice = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2") / 32768
    pitch, _ = pyworld.harvest(voice, 24000, f0_floor=60, f0_ceil=400)
    return len(voice), np.log2(pitch[pitch > 0]).std(), abs(voice[-9000:]).max()


def test_livelier_pitch(tmp_path):
    pytest.importorskip("pyworld")
    path = tmp_path / "a.wav"
    tone(path)
    before = spread(path)
    assert expression.liven(path)
    after = spread(path)
    assert after[0] == before[0]
    assert 1.2 < after[1] / before[1] < 1.4
    assert after[2] < 0.01


def test_pitch_without_the_package(tmp_path, monkeypatch, capsys):
    path = tmp_path / "a.wav"
    tone(path)
    original = path.read_bytes()
    monkeypatch.setattr(expression, "available", lambda: False)
    assert not expression.liven(path) and path.read_bytes() == original
    assert "pyworld" in capsys.readouterr().out


def test_matching_prefers_spoken_words_and_numbers():
    labels = ["Dividing weights", "1.49", "-3.41", "3", "Integer"]
    flat = [[0.2] * 5]
    assert pointer.refine(flat, ["Look at the third one, at one point four nine."], labels) == [1]
    assert pointer.refine(flat, ["Now something else entirely."], labels) == [-1]
    assert pointer.refine([[0.9, 0.1, 0.1, 0.95, 0.1]], ["We divide each weight."], labels) == [0]
    assert pointer.refine([[]], ["Nothing on the slide."], []) == [-1]


def picture():
    s = slide()
    s["frames"] = 600
    s["layers"] = [
        dict(
            layer("Image"), x=0, y=0, w=1920, h=1080, length=600,
            regions=[["Left", 0.1, 0.5, 0.1, 0.05], ["Right", 0.6, 0.5, 0.1, 0.05], ["Older deck", 0.1, 0.8]],
        )
    ]
    return s


def test_pointer_glides_and_highlights():
    s = picture()
    anchors = prod.regions(s)
    clip = dict(layer("Audio"), length=500, narration=True)
    times = [[0, 48000], [48000, 96000], [144000, 192000], [192000, 240000]]
    pointer.place(s, clip, times, [0, 0, 1, 2], anchors)
    marks = [o for o in s["layers"] if o["kind"] == "Rectangle"]
    dots = [o for o in s["layers"] if o["kind"] == "Ink"]
    # The same target is one highlight, and it stays through the pause that follows.
    assert [(o["start"], o["length"]) for o in marks] == [(0, 180), (180, 60)]
    assert [(o["start"], o["length"]) for o in dots] == [(0, 180), (180, 60), (240, 60)]
    assert marks[0]["x"] == 182 and marks[0]["w"] == 212
    assert dots[0]["points"] == [[0, 166, 540]]
    assert dots[1]["points"][0] == [0, 166, 540] and dots[1]["points"][-1] == [15, 1126, 540]
    director.direct(s)
    assert director.camera(s, 210)[1] == pytest.approx(-0.13 * 1126)
    pointer.place(s, clip, times, [-1] * 4, anchors)
    assert not any(o.get("pointer") for o in s["layers"])


def test_chosen_targets_win():
    anchors = [["7", 0, -1, 1, 1], ["Weight", 0, -1, 2, 2], ["7", 0, -1, 3, 3]]
    lines = ["First.", "Second.", "Third."]
    kept = pointer.remember([2, -1, 1], lines, anchors)
    assert pointer.recall(kept, lines, anchors, [0, 0, 0]) == [2, -1, 1]
    assert pointer.recall(kept, ["New.", "First."], anchors, []) == [-1, 2]
    assert pointer.recall({"First.": ["Gone", 0]}, lines, anchors, [1, 1, 1]) == [1, 1, 1]


def test_edit_targets(studio):
    w = studio
    s = w.s
    s["notes"] = "Start here. Then go there."
    s["frames"] = 600
    s["layers"] = [picture()["layers"][0]]
    clip = dict(layer("Audio"), narration=True, script=s["notes"], length=120, asset="")
    s["layers"].append(clip)
    clip.update(produced=True, times=[[0, 48000], [48000, 96000]], picks=[0, -1])

    def choose():
        dialog = QApplication.activeModalWidget()
        boxes = dialog.findChildren(QComboBox)
        assert [b.currentIndex() for b in boxes] == [1, 0]
        boxes[1].setCurrentIndex(2)
        dialog.accept()

    QTimer.singleShot(20, choose)
    pointer.edit(w)
    assert [o["text"] for o in w.s["layers"] if o.get("pointer") and o["kind"] == "Ink"] == ["Focus • Left", "Focus • Right"]
    assert w.s["pointer_targets"] == {"Start here.": ["Left", 0], "Then go there.": ["Right", 0]}
    w.history(False)
    assert "pointer_targets" not in w.s


def test_export_size_is_remembered(studio, monkeypatch):
    w = studio
    assert authoring.export_height(w) == "720"
    offered = []

    def item(parent, title, label, items, current, editable):
        offered.append(items[current])
        return ("1080", True) if label == "Resolution" else ("Current slide", True)

    monkeypatch.setattr(QInputDialog, "getItem", item)
    monkeypatch.setattr("slidestudio.production_ui.target", lambda *a, **k: None)
    w.publish()
    w.publish()
    assert [x for x in offered if x in authoring.HEIGHTS] == ["720", "1080"]
    w.workspace.setValue("export/height", "nonsense")
    assert authoring.export_height(w) == "720"
