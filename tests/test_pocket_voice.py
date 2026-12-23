"""Alba, the default narrator of new projects, reads through a helper process in its own Python environment."""

import os
import sys
import wave
from types import SimpleNamespace

import numpy as np
import pytest

from slidestudio import assistant_ui, domain, lecture, models, natural, pocket_voice, production, production_ui, tools

TORCH = """
def set_num_threads(n): pass
def manual_seed(n): pass
"""
POCKET = """
import numpy as np
print("a library that prints")
class Audio:
    def __init__(self, data): self.data = data
    def detach(self): return self
    cpu = float = detach
    def numpy(self): return self.data
class TTSModel:
    sample_rate = 24000
    @classmethod
    def load_model(cls): return cls()
    def get_state_for_audio_prompt(self, name):
        assert name == "alba"
        return name
    def generate_audio(self, state, text):
        if "boom" in text: raise ValueError("bad text")
        print("noise")
        return Audio(np.full((1, 100 * len(text)), 0.25, dtype="float32"))
"""


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    """A stand-in for the installed environment, with a small fake of the speech model."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    root = pocket_voice.runtime()
    (root / "bin").mkdir(parents=True)
    (root / "fake").mkdir()
    (root / "fake/torch.py").write_text(TORCH)
    (root / "fake/pocket_tts.py").write_text(POCKET)
    pocket_voice.interpreter().write_text(
        f'#!/bin/sh\nPYTHONPATH="$PYTHONPATH:{root}/fake" exec "{sys.executable}" "$@"\n'
    )
    pocket_voice.interpreter().chmod(0o755)
    (root / "ready").touch()
    pocket_voice.helper.cache_clear()
    yield root
    if pocket_voice.helper.cache_info().currsize:
        process = pocket_voice.helper()
        process.stdin.close()
        assert process.wait(10) == 0  # it ends by itself with the narration
        process.stdout.close()
    pocket_voice.helper.cache_clear()


def test_helper_returns_samples_and_errors(runtime):
    assert np.frombuffer(pocket_voice.audio_chunk("Hello"), "<i2").tolist() == [8191] * 500
    with pytest.raises(RuntimeError, match="bad text"):
        pocket_voice.audio_chunk("boom")
    louder = np.frombuffer(pocket_voice.audio_chunk("Hello " * 20, 0.84, 1.18), "<i2")
    assert len(louder) == pytest.approx(12000 / 0.84, rel=0.1) and louder.max() > 9000
    assert os.getpid() != pocket_voice.helper().pid and pocket_voice.helper.cache_info().misses == 1


def test_helper_that_stops_is_reported(runtime):
    pocket_voice.helper().kill()
    pocket_voice.helper().wait()
    pocket_voice.helper().stdout.close()
    pocket_voice.helper().stdout = open(os.devnull, "rb")
    with pytest.raises(RuntimeError, match="stopped unexpectedly"):
        for _ in range(3):
            pocket_voice.ask("Hello")


def test_batch_and_production(runtime, tmp_path, monkeypatch):
    from slidestudio import ai

    monkeypatch.setattr(ai, "synthesizer", lambda: pytest.fail("Kokoro is not needed"))
    settings = dict(domain.project()["speech"], teaching="Professional")
    tools.process("batch", tmp_path, voice=pocket_voice.VOICE, speech=settings, scripts=["One idea. **Two** more ideas follow."])
    with wave.open(str(tmp_path / "Voice-1.wav")) as f:
        assert f.getparams()[:3] == (1, 2, 24000) and f.getnframes() > 2000
    page = dict(script="The first full sentence is here. The second full sentence is here.", anchors=[])
    (result,) = production.produce(tmp_path, [page], pocket_voice.VOICE, settings, False)
    assert len(result["times"]) == 2


def test_calm_is_albas_own_speed():
    settings = domain.project()["speech"]
    assert domain.project()["narrator_voice"] == pocket_voice.VOICE
    assert natural.rate(settings, pocket_voice.VOICE) == 1.0
    assert natural.rate({"pacing": "Natural, slow"}, pocket_voice.VOICE) < 1 < natural.rate({"pacing": "Natural"}, pocket_voice.VOICE)


def test_the_voice_decides_what_must_be_installed(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert not models.available(pocket_voice.NAME)
    with pytest.raises(RuntimeError, match="Install Alba"):
        pocket_voice.helper()
    assert models.voice_model("af_heart") == "Kokoro" and models.voice_model("ap_alba") == pocket_voice.NAME
    assert [v.split()[-1] for v in lecture.voices][:2] == ["ap_alba", "af_heart"]
    asked = []

    class Manager:
        def __init__(self, w):
            self.log = SimpleNamespace(setPlainText=asked.append)

        def exec(self):
            pass

    monkeypatch.setattr("slidestudio.professional.Manager", Manager)
    monkeypatch.setattr(models, "available", lambda name: False)
    window = SimpleNamespace(error=pytest.fail)
    for voice in ("ap_alba", "af_heart"):
        assistant_ui.run(window, dict(mode="batch", voice=voice), pytest.fail)
        production_ui.render(window, [dict(notes="Words")], voice, False, True, True)
    assert [("Alba" in text, "Kokoro" in text) for text in asked] == [(True, False)] * 2 + [(False, True)] * 2


def test_manager_lists_alba_first(qtbot, tmp_path, monkeypatch):
    from slidestudio.professional import Manager

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    everything = Manager(None)
    qtbot.addWidget(everything)
    assert list(everything.labels)[0] == pocket_voice.NAME and "Kokoro" in everything.labels
    mine = Manager(None, personal_only=True)
    qtbot.addWidget(mine)
    assert pocket_voice.NAME not in mine.labels
