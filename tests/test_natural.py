"""The optional Natural reading paces. Without one, narration must stay exactly as it was."""

import wave
from shutil import copyfile

import numpy as np
import pytest

from slidestudio import ai, domain, natural, production, speakable, speech, tools

SCRIPT = (
    "Dr. Berger recorded the first human brain waves in 1924. He read the traces every evening for years. "
    "What did he find? The rhythm slowed when his patients closed their eyes.\n"
    "• Alpha waves are 8 to 13 Hz.\n[pause 2]\nThe end is near for this example lecture on brain rhythms."
)
CALM = dict(speed=0.8, pacing="Natural, calm", slide_pause=1.5, paragraph_pause=0.8, point_pause=0.6)


@pytest.fixture
def voice(monkeypatch):
    calls = []

    class Engine:
        def create(self, text, **kwargs):
            calls.append((text, kwargs["speed"]))
            return np.ones(2400) * 0.1, 24000

    monkeypatch.setattr(ai, "synthesizer", Engine)
    return calls


def silences(path):
    """Lengths of the silent stretches between spoken pieces, in seconds."""
    with wave.open(str(path)) as f:
        samples = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2")
    edges = np.flatnonzero(np.diff((samples != 0).astype(int)))
    return [round((b - a) / 24000, 2) for a, b in zip(edges[::2], edges[1::2], strict=False)]


def test_manual_is_unchanged(tmp_path, voice):
    prefs = domain.project()["speech"]
    assert prefs.pop("pacing") == "Natural, calm" and natural.setting(natural.MANUAL) == {}
    tools.process("batch", tmp_path, voice="af_heart", speech=dict(prefs, teaching="Professional"), scripts=[SCRIPT])
    assert {speed for _text, speed in voice} == {0.8} and len(voice) == 3
    assert voice[0][0].startswith("Dr. Berger recorded") and "one thousand nine hundred" in voice[0][0]
    assert silences(tmp_path / "Voice-1.wav") == [0.6, 2.0]


def test_natural_batch(tmp_path, voice):
    tools.process("batch", tmp_path, voice="af_heart", speech=CALM, scripts=[SCRIPT])
    said = [text for text, _speed in voice]
    assert said[0] == "Doctor Berger recorded the first human brain waves in nineteen twenty-four."
    assert "He red the traces" in said[1] and "eight to thirteen hertz" in " ".join(said) and len(said) == 5
    assert {speed for _text, speed in voice} == {round(0.92 * natural.VOICE_PACE["af_heart"], 3)}
    first, second, third, point_or_end, *_ = gaps = silences(tmp_path / "Voice-1.wav")
    assert all(0.4 < x < 0.85 for x in (first, second)) and first != second
    assert natural.PACES["Natural, calm"][3] in gaps and 2.0 in gaps  # the written pause wins


def test_natural_production_times_and_retake(tmp_path, voice):
    page = dict(script=SCRIPT, anchors=[])
    (first,) = production.produce(tmp_path, [page], "af_heart", CALM, False)
    assert first["script"] == SCRIPT and len(first["times"]) == len(production.sentences(SCRIPT))
    rests = [round((b[0] - a[1]) / 24000, 3) for a, b in zip(first["times"], first["times"][1:], strict=False)]
    assert rests[0] == 0  # "Dr." is not the end of a sentence
    assert all(0.4 < x < 0.85 for x in rests[1:4])
    old = tmp_path / "old.wav"
    copyfile(tmp_path / "Voice-1.wav", old)
    voice.clear()
    page.update(retake=2, sentence_speed=0.5, old=dict(script=SCRIPT, times=first["times"], path=str(old), opening=""))
    (again,) = production.produce(tmp_path, [page], "af_heart", CALM, False)
    assert again["times"] == first["times"] and len(voice) == 1
    assert voice[0][1] == 0.5  # half the pace, at the voice's lower limit


def test_question_style_does_not_double_the_rest(tmp_path, voice):
    prefs = dict(CALM, style="Conversational")
    script = "What changes in the signal here? The alpha rhythm gets larger when the eyes close."
    (result,) = production.produce(tmp_path, [dict(script=script, anchors=[])], "af_heart", prefs, False)
    a, b = result["times"]
    assert a[1] == b[0] and silences(tmp_path / "Voice-1.wav") == [0.45]
    tools.process("batch", tmp_path, voice="af_heart", speech=prefs, scripts=[script])
    assert silences(tmp_path / "Voice-1.wav") == [0.45]


@pytest.mark.parametrize("text, said", [
    ("Sampled at 1200 Hz with N = 1500.", "Sampled at 1200 Hz with N = 1500."),
    ("In 1500 ms it ends. In 1024 samples.", "In 1500 ms it ends. In 1024 samples."),
    ("In 1984 Smith (Berger, 1929) began.", "In nineteen eighty-four Smith (Berger, nineteen twenty-nine) began."),
    ("Appendix C shows a Type II error.", "Appendix C shows a Type two error."),
    ("Gen AI is new.", "Gen AI is new."),
    ("The 10/20 system on the 2nd day.", "The 10 20 system on the second day."),
    ("First read the paper. We had read it.", "First read the paper. We had red it."),
    ("Close the loop close to zero.", "Cloze the loop close to zero."),
    ("See Fig. 3, e.g. the peak.", "See figure 3, for example the peak."),
])
def test_lecture_words(text, said):
    assert speakable.english(text) == said


def test_emphasis_and_other_voices(tmp_path, voice):
    text = "This is **a key idea. It matters** for the rest of the lecture. Then we go on to the next one, slowly."
    groups = [g for g, _s in natural.phrases(text, CALM)]
    assert all(g.count("**") % 2 == 0 for g in groups) and " ".join(groups) == text
    tools.process("batch", tmp_path, voice="ef_dora", speech=CALM, scripts=["El Dr. Ruiz vive aquí en 1984. ¿Está bien?"])
    assert "Doctor" not in voice[-1][0] and "1984" in " ".join(t for t, _s in voice)
    assert natural.rate(CALM, "a_personal", personal=True) == 0.92


def test_choice_in_both_dialogs(qtbot, monkeypatch, tmp_path):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QComboBox
    from slidestudio import ai_studio, authoring
    from slidestudio.studio import Studio

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    w = Studio()
    qtbot.addWidget(w)
    w.confirm = lambda: True
    assert w.data["speech"].pop("pacing") == "Natural, calm"
    before = dict(w.data["speech"])
    d = ai_studio.StudioDialog(w)
    qtbot.addWidget(d)
    assert d.pace.currentText() == natural.MANUAL and d.speed.isEnabled()
    d.apply()
    assert "pacing" not in w.data["speech"]
    assert {k: w.data["speech"][k] for k in before} == before
    d.pace.setCurrentText("Natural")
    assert not d.speed.isEnabled() and not d.pauses["paragraph_pause"].isEnabled()
    assert d.pauses["slide_pause"].isEnabled()
    d.apply()
    assert w.data["speech"]["pacing"] == "Natural" and w.data["speech"]["speed"] == 0.80
    w.s["notes"] = "one two three " * 31
    w.narrator.update_stats()
    assert "~36s" in w.narrator.stats.text()

    def back():
        dialog = QApplication.activeModalWidget()
        box = next(b for b in dialog.findChildren(QComboBox) if b.accessibleName() == "Reading pace")
        assert box.currentText() == "Natural"
        box.setCurrentText(natural.MANUAL)
        dialog.accept()

    QTimer.singleShot(20, back)
    authoring.settings(w)
    assert "pacing" not in w.data["speech"]


def test_older_takes_stay_current():
    prefs = domain.project()["speech"]
    del prefs["pacing"]
    take = dict(narration=True, script="A", speech=dict(prefs))
    assert not speech.outdated(take, dict(notes="A"), dict(speech=prefs))
    assert speech.outdated(take, dict(notes="A"), dict(speech=dict(prefs, pacing="Natural")))
