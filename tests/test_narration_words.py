import wave
import numpy as np
import pytest
from slidestudio import ai, production, speech, tools


@pytest.mark.parametrize(
    "style,seconds",
    [
        ("Professional", 0),
        ("Conversational", 0.45),
        ("Expressive", 0.65),
        ("Storytelling", 0.8),
    ],
)
def test_silent_question(tmp_path, monkeypatch, style, seconds):
    calls = []

    class Engine:
        def create(self, text, **kwargs):
            calls.append(text)
            return np.ones(2400) * 0.1, 24000

    monkeypatch.setattr(ai, "synthesizer", Engine)
    text = "What changes? Notice the peak. Why?"
    prefs = dict(style=style)
    tools.process("batch", tmp_path, voice="af_sky", scripts=[text], speech=prefs)
    assert " ".join(calls) == text
    calls.clear()
    (result,) = production.produce(
        tmp_path, [dict(script=text, anchors=[])], "bf_emma", prefs, focus=False
    )
    assert " ".join(calls) == text == result["script"]
    assert result["times"][0] == [0, 2400 + round(seconds * 24000)]
    with wave.open(str(tmp_path / "Voice-1.wav")) as f:
        f.setpos(2400)
        assert f.readframes(round(seconds * 24000)) == bytes(2 * round(seconds * 24000))


def test_written_pause_and_acronyms():
    prefs = dict(style="Expressive")
    assert (
        speech.paced("What is HMM? [pause 1] Notice this.", prefs)
        == "What is HMM? [pause 1] Notice this."
    )
    assert speech.paced("Notice the peak.", prefs) == "Notice the peak."
    assert speech.paced("What changes?", prefs, "ef_dora") == "What changes?"
