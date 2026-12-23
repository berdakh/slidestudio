import wave

import numpy as np
import pytest

from slidestudio import ai, delivery, domain, production, speech, tools, persistence


SOURCE = "Alpha waves typically occur between 8 and 13 hertz. Their amplitude increases when the eyes are closed."


@pytest.mark.parametrize("style", delivery.STYLES)
def test_modes(tmp_path, monkeypatch, style):
    calls = []

    class Engine:
        def create(self, text, **kwargs):
            calls.append(text)
            return np.ones(4800) * 0.2, 24000

    monkeypatch.setattr(ai, "synthesizer", Engine)
    prefs = dict(teaching=style)
    voice = "af_sky"
    intro = delivery.opening(SOURCE, prefs, voice)
    tools.process("batch", tmp_path, voice=voice, speech=prefs, scripts=[SOURCE])
    batch = " ".join(calls)
    assert batch.endswith(speech.academic(SOURCE))
    assert not delivery.HESITATION.search(batch)
    calls.clear()
    (result,) = production.produce(
        tmp_path, [dict(script=SOURCE, anchors=[])], voice, prefs, False
    )
    assert " ".join(calls) == batch
    assert result["script"] == SOURCE and len(result["times"]) == 2
    if style == "Professional":
        assert batch == speech.academic(SOURCE) and not intro
        assert result["times"][0][0] == 0
    else:
        assert batch.startswith(intro.split(" [pause")[0])
        delay = round(delivery.PAUSES[style] * 24000)
        assert result["times"][0][0] == 4800 + delay
        with wave.open(str(tmp_path / "Voice-1.wav")) as f:
            f.setpos(4800)
            assert f.readframes(delay) == bytes(2 * delay)
        page = domain.slide()
        production.decorate(page, {"length": 300}, result)
        labels = " ".join(o["text"] for o in page["layers"] if o.get("caption"))
        assert labels == intro.split(" [pause")[0] + " " + SOURCE


def test_context_frequency_and_legacy(tmp_path):
    prefs = domain.project()["speech"]
    assert prefs["teaching"] == "Professional"
    assert not delivery.opening(SOURCE, prefs, "af_sky")
    prefs["teaching"] = delivery.DEFAULT
    assert not delivery.opening(SOURCE, {}, "af_sky")
    assert not delivery.opening(SOURCE, prefs, "ef_dora")
    assert not delivery.opening(SOURCE, dict(prefs, frequency="Off"), "af_sky")
    openings = [delivery.opening(SOURCE, prefs, "af_sky", i) for i in range(6)]
    assert [i for i, opening in enumerate(openings) if opening] == [0, 3]
    assert "variables" in delivery.opening("Consideration of x = y.", prefs, "af_sky")
    assert "figure" in delivery.opening("This chart shows a curve.", prefs, "af_sky")
    assert (
        len(
            {
                delivery.opening(SOURCE, dict(teaching=s), "af_sky")
                for s in delivery.STYLES
            }
        )
        == 5
    )
    old = domain.project()
    del old["speech"]
    path = tmp_path / "manifest.json"
    persistence.write(path, old)
    assert persistence.read(path) == old


def test_custom_opening(qtbot, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication, QPlainTextEdit
    from PySide6.QtCore import QTimer
    from slidestudio import ai_studio, authoring
    from slidestudio.studio import Studio

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    w = Studio()
    qtbot.addWidget(w)
    w.confirm = lambda: True
    w.s["notes"] = SOURCE
    d = ai_studio.StudioDialog(w)
    qtbot.addWidget(d)
    assert w.narrator.voice.currentText().endswith("am_echo")
    assert d.voice.currentText().endswith("am_echo")
    assert d.pace.currentText() == "Natural"
    assert d.expression.currentText() == "Livelier"
    assert d.speed.value() == 1.0
    assert d.teaching.currentText() == "Professional"
    assert d.frequency.currentText() == "Sparse"
    assert {key: field.value() for key, field in d.pauses.items()} == {
        "slide_pause": 2.0,
        "paragraph_pause": 1.2,
        "point_pause": 0.7,
        "key_pause": 2.0,
        "ask_pause": 3.0,
    }
    d.teaching.setCurrentText("Interactive Tutor")
    d.frequency.setCurrentText("Every slide")
    d.apply()

    def save():
        dialog = QApplication.activeModalWidget()
        field = next(
            f for f in dialog.findChildren(QPlainTextEdit) if not f.isReadOnly()
        )
        field.setPlainText("Can you predict the change?")
        dialog.accept()

    QTimer.singleShot(20, save)
    authoring.edit_opening(w, "Interactive Tutor", "af_sky")
    assert w.s["notes"] == SOURCE
    assert (
        delivery.opening(
            SOURCE, w.data["speech"], "af_sky", **delivery.context(w.data, w.s)
        )
        == "Can you predict the change? [pause 2.5]"
    )
    assert w.data["speech"]["frequency"] == "Every slide"


def test_voice_on_project_reset(qtbot, tmp_path):
    from slidestudio.studio import Studio

    w = Studio()
    qtbot.addWidget(w)
    legacy = domain.project()
    del legacy["narrator_voice"]
    legacy["speech"] = {"speed": 1.15, "point_pause": 0.25}
    w.reset(legacy, tmp_path / "legacy", False)
    assert w.narrator.voice.currentText().endswith("af_heart")
    assert w.data["speech"] == {"speed": 1.15, "point_pause": 0.25}

    older_project = domain.project()
    older_project["narrator_voice"] = "bm_george"
    w.reset(older_project, tmp_path / "saved", False)
    assert w.narrator.voice.currentText().endswith("bm_george")

    w.reset(domain.project(), tmp_path / "new", False)
    assert w.narrator.voice.currentText().endswith("am_echo")


def test_edited_opening_and_retake(tmp_path, monkeypatch):
    from shutil import copyfile

    class Engine:
        def create(self, text, **kw):
            return np.full(2400, 0.1), 24000

    monkeypatch.setattr(ai, "synthesizer", Engine)
    prefs = dict(teaching=delivery.DEFAULT)
    page = dict(
        script=SOURCE,
        anchors=[],
        overrides={delivery.DEFAULT: "Let's think about this."},
    )
    (first,) = production.produce(tmp_path, [page], "af_sky", prefs, False)
    saved = tmp_path / "old.wav"
    copyfile(tmp_path / "Voice-1.wav", saved)
    page.update(
        retake=1, old=dict(script=SOURCE, times=first["times"], path=str(saved))
    )
    (result,) = production.produce(tmp_path, [page], "af_sky", prefs, False)
    assert result == first
    assert saved.read_bytes() == (tmp_path / "Voice-1.wav").read_bytes()
    assert not delivery.opening(
        SOURCE, prefs, "af_sky", overrides={delivery.DEFAULT: "Hmm, pay attention."}
    )
    assert not delivery.opening(
        SOURCE, prefs, "af_sky", overrides={delivery.DEFAULT: ""}
    )


def test_review_local_suggestion(tmp_path, qtbot, monkeypatch):
    from PySide6.QtWidgets import QApplication, QPlainTextEdit, QPushButton
    from PySide6.QtCore import QTimer
    from slidestudio import authoring, production_ui
    from slidestudio.studio import Studio

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    w = Studio()
    qtbot.addWidget(w)
    w.confirm = lambda: True
    w.s["notes"] = SOURCE
    requests = []

    def mock_run(w, req, callback):
        requests.append(req)
        callback(["What changes in the signal?"], tmp_path)

    monkeypatch.setattr(authoring, "run", mock_run)

    def review():
        dialog = QApplication.activeModalWidget()
        next(b for b in dialog.findChildren(QPushButton) if "Qwen" in b.text()).click()
        editable = next(
            f for f in dialog.findChildren(QPlainTextEdit) if not f.isReadOnly()
        )
        assert editable.toPlainText() == "What changes in the signal?"
        dialog.reject()

    QTimer.singleShot(20, review)
    authoring.edit_opening(w, delivery.DEFAULT, "af_sky")
    assert requests[0]["guidance"] == delivery.DEFAULT
    assert w.s["notes"] == SOURCE and "teaching_openings" not in w.s
    monkeypatch.setattr(production_ui.script_editor, "edit", lambda *a: (a[-1], True))
    monkeypatch.setattr(
        production_ui, "run", lambda w, req, callback: requests.append(req)
    )
    production_ui.preview(w, "af_sky")
    assert (
        requests[-1]["text"] == SOURCE and requests[-1]["teaching"] == "Professional"
    )
