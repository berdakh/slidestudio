import wave

import numpy as np
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches

from slidestudio import ai, ppt_style, production, speech, tools
from slidestudio import persistence as db


def test_editable_background(tmp_path, qapp):
    doc = Presentation()
    fill = doc.slide_master.background.fill
    fill.solid()
    fill.fore_color.rgb = RGBColor.from_string("0E3A5F")
    page = doc.slides.add_slide(doc.slide_layouts[6])
    box = page.shapes.add_shape(MSO_SHAPE.RECTANGLE, *map(Inches, [1, 1, 5, 2]))
    box.fill.background()
    p = box.text_frame.paragraphs[0]
    for word, color in [("EEG ", "FFFFFF"), ("signal", "ABCDEF")]:
        run = p.add_run()
        run.text = word
        run.font.color.rgb = RGBColor.from_string(color)
    notes = page.notes_slide.notes_text_frame
    notes.text = "Intro\vNext\nPoint"
    notes.paragraphs[1]._p.get_or_add_pPr().append(OxmlElement("a:buAutoNum"))
    second = doc.slides.add_slide(doc.slide_layouts[0])
    second.shapes.title.text = "Title"
    fill = second.background.fill
    fill.solid()
    fill.fore_color.rgb = RGBColor.from_string("F4F2EC")
    path = tmp_path / "deck.pptx"
    doc.save(path)
    db.prepare(tmp_path)
    tools.deck(tmp_path, path, True)
    a, b = db.read(tmp_path / "manifest.json")["slides"]
    assert a["bg"] == "#0E3A5F" and b["bg"] == "#F4F2EC"
    assert a["notes"] == "Intro\nNext\n• Point"
    (obj,) = a["layers"]
    assert obj["color"] == "#FFFFFF" and obj["runs"] == [[4, 10, {"color": "#ABCDEF"}]]
    assert ppt_style.edge_color(Image.new("RGB", (100, 80), "#0E3A5F")) == "#0E3A5F"


def test_pause_rules():
    assert list(speech.parts(speech.paced("Intro\v\vBody\n• A\n2. B", {}))) == [
        "Intro",
        0.6,
        "Body",
        0.35,
        "A",
        0.35,
        "2. B",
    ]
    assert list(speech.parts(speech.paced("Hello\n[pause 1]\nWorld", {}))) == [
        "Hello",
        1,
        "World",
    ]
    assert speech.paced("Hello\nWorld", {"paragraph_pause": 0}) == "Hello World"
    a, b, c = {"notes": ""}, {}, {"omit": True}
    d = {"slides": [a, b, c], "speech": {"slide_pause": 1.5}}
    assert speech.tail_frames(a, d) == 45 and speech.tail_frames(b, d) == 12
    a["notes"] = "Hello [pause 1]"
    assert speech.tail_frames(a, d) == 0


def test_production_silence(tmp_path, monkeypatch):
    class Voice:
        def create(self, *args, **kwargs):
            return np.ones(24000) * 0.1, 24000

    monkeypatch.setattr(ai, "synthesizer", Voice)
    script = "Intro.\n\nNext.\n• One.\n2. Two."
    page = {"script": script, "anchors": []}
    (result,) = production.produce(tmp_path, [page], "af_heart", {}, False)
    assert result["times"] == [
        [0, 24000],
        [38400, 62400],
        [70800, 94800],
        [103200, 127200],
    ]
    assert production.replace_sentence(script, 1, "Another.") == script.replace(
        "Next.", "Another."
    )
    ai.narrate(script, "af_heart", tmp_path / "batch.wav")
    for name in ["batch.wav", "Voice-1.wav"]:
        with wave.open(str(tmp_path / name)) as f:
            assert f.getnframes() == 127200
            samples = np.frombuffer(f.readframes(127200), dtype="<i2")
            for a, b in result["times"]:
                assert samples[a:b].all()
            assert np.count_nonzero(samples) == 96000
    slide = {"layers": []}
    production.decorate(slide, {"length": 159}, result, True, False)
    assert [o["start"] for o in slide["layers"]] == [0, 48, 88, 129]
    assert (
        production.replace_sentence("First.\n[pause 1]\nNext.", 1, "Last.")
        == "First.\n[pause 1]\nLast."
    )


def test_slide_duration_respects_media(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from slidestudio import domain, lecture

    data = domain.project()
    data["speech"] = {"slide_pause": 1.25}
    a = data["slides"][0]
    b = domain.slide()
    data["slides"].append(b)
    a["notes"] = b["notes"] = "Hi"
    b["layers"] = [domain.layer("Video")]
    monkeypatch.setattr(lecture.media, "probe", lambda _: {"frames": 30, "width": 0})
    monkeypatch.setattr(db, "ingest", lambda *args: "voice-key")
    lecture.apply_voices(
        SimpleNamespace(root=tmp_path, data=data), [a, b], tmp_path, "af_heart"
    )
    assert a["frames"] == a["layers"][0]["length"] == 68
    assert b["frames"] == b["layers"][0]["length"] == 300
