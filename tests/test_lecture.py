import os, shutil, subprocess
from pathlib import Path
import pytest
from pptx import Presentation
from pptx.util import Inches
from PIL import Image
from slidestudio import tools, lecture, persistence as db, media
from slidestudio.studio import Studio
from slidestudio.assistant_ui import run
from slidestudio.export import export


def powerpoint(path):
    deck = Presentation()
    for title, notes in [
        ("Neural signals", "Electrodes on the scalp detect small changes in voltage."),
        ("EEG rhythms", "We measure the frequency of a rhythm in cycles per second."),
    ]:
        s = deck.slides.add_slide(deck.slide_layouts[0])
        s.shapes.title.text = title
        s.notes_slide.notes_text_frame.text = notes
    deck.save(str(path))


@pytest.fixture
def studio(qtbot):
    w = Studio()
    qtbot.addWidget(w)
    w.confirm = lambda: True
    w.error = lambda msg: pytest.fail(str(msg))
    w.show()
    return w


@pytest.mark.parametrize("ext", ["pdf", "pptx"])
def test_open(studio, tmp_path, ext):
    path = tmp_path / ("My lecture." + ext)
    if ext == "pdf":
        Image.new("RGB", (400, 300), "blue").save(
            path, save_all=True, append_images=[Image.new("RGB", (400, 300), "red")]
        )
    else:
        powerpoint(path)
    dest = tmp_path / "project"
    dest.mkdir()
    run(
        studio,
        dict(mode="deck", path=str(path), editable=ext == "pptx"),
        lambda _, folder: lecture.load_deck(studio, folder, dest),
    )
    assert len(studio.slides) == 2
    if ext == "pdf":
        assert studio.obj["w"] == 1440 and studio.obj["locked"]
    else:
        assert studio.obj["kind"] == "Text" and "scalp" in studio.s["notes"]
    assert db.read(dest / "manifest.json") == studio.data


def test_equation_audio(tmp_path):
    tools.process("math", tmp_path, formula=r"\alpha=\frac{1}{2}")
    assert Image.open(tmp_path / "formula.png").width > 30
    src = tmp_path / "tone.wav"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", str(src)],
        check=True,
    )
    peaks = tools.process("sound", tmp_path, path=str(src), clean=True)
    assert (
        len(peaks) == 30
        and max(peaks) > 0
        and media.probe(tmp_path / "Clean.wav")["audio"]
    )


@pytest.mark.skipif(
    not shutil.which("soffice") or os.getenv("TEST_AI") != "1",
    reason="Needs Impress and AI",
)
def test_narrated_deck(studio, tmp_path):
    w = studio
    path = tmp_path / "Two slides.pptx"
    powerpoint(path)
    dest = tmp_path / "lecture"
    dest.mkdir()
    run(
        w,
        dict(mode="deck", path=str(path)),
        lambda _, folder: lecture.load_deck(w, folder, dest),
    )
    assert len(w.slides) == 2 and w.obj["kind"] == "Image"
    assert "Neural signals" in w.slides[0]["source_text"]
    run(
        w,
        dict(mode="batch", scripts=[s["notes"] for s in w.slides], voice="af_heart"),
        lambda _, folder: lecture.add_voices(w, w.slides, folder, "af_heart"),
    )
    assert w.save()
    w.reset(db.read(dest / "manifest.json"), dest, True)
    saved = w.snapshot()[0]["slides"][0]
    w.nav.setCurrentRow(1)
    w.s["notes"] = "A frequency of ten hertz means ten cycles each second."
    run(
        w,
        dict(mode="batch", scripts=[w.s["notes"]], voice="am_adam"),
        lambda _, folder: lecture.add_voices(w, [w.s], folder, "am_adam"),
    )
    assert w.slides[0] == saved and len(w.layers) == 2
    assert w.s["frames"] == w.obj["length"] + 12
    assert w.save()
    out = tmp_path / "lecture.mp4"
    export(w.data, dest, out, 720)
    assert abs(media.probe(out)["frames"] - sum(s["frames"] for s in w.slides)) <= 1


def test_separate(studio, tmp_path):
    from slidestudio.export import separate

    studio.s["frames"] = 4
    studio.change("copy")
    studio.s["frames"] = 6
    separate(studio.data, studio.root, tmp_path, 720)
    for i, length in enumerate([4, 6], 1):
        assert abs(media.probe(tmp_path / f"Slide-{i:03d}.mp4")["frames"] - length) <= 1
    with pytest.raises(ValueError):
        separate(studio.data, studio.root, tmp_path, 720)


@pytest.mark.skipif(os.getenv("TEST_AI") != "1", reason="Needs local models")
def test_spanish_small(tmp_path):
    from slidestudio.ai import narrate, transcribe

    path = tmp_path / "narration.wav"
    narrate("Hoy vamos a estudiar las señales eléctricas del cerebro.", "ef_dora", path)
    text = " ".join(x[2] for x in transcribe(str(path), 0, 300, "small"))
    assert "cerebro" in text.lower()


def test_review_scripts(studio, tmp_path):
    from slidestudio import authoring
    from slidestudio.domain import slide
    from PySide6.QtCore import Qt

    w = studio
    w.s["notes"] = "Original"
    w.slides.append(slide())
    pages = [
        authoring.snapshot(w, s, tmp_path / f"{i}.png") for i, s in enumerate(w.slides)
    ]
    assert "Your title" in pages[0]["text"]
    r = authoring.Review(w, list(enumerate(w.slides)), pages, ["One", "Two"])
    assert r.rows[0][0].checkState(0) == Qt.Unchecked
    r.reject()
    assert w.s["notes"] == "Original" and not w.slides[1].get("notes")
    r.rows[0][0].setCheckState(0, Qt.Checked)
    r.rows[1][2].setPlainText("Edited")
    r.apply(w)
    assert [s["notes"] for s in w.slides] == ["One", "Edited"]
    authoring.restore(w)
    assert w.s["notes"] == "Original"
    w.history(False)
    w.history(False)
    assert w.s["notes"] == "Original" and not w.slides[1].get("notes")


def test_speech_controls():
    from slidestudio.speech import parts, outdated

    assert list(parts("EEG EEGs [pause 0.6] 10 Hz", "EEG = E E G\nHz = hertz")) == [
        "E E G EEGs",
        0.6,
        "10 hertz",
    ]
    o = dict(narration=True, script="A")
    assert outdated(o, dict(notes="A"), dict(speech={"speed": 1.3}))
    assert not outdated(o, dict(notes="A"), {})


@pytest.mark.parametrize(
    "script,terms",
    [("test", "A"), ("test", "=missing"), ("A [pause 11]", ""), ("[pause 1]", "")],
)
def test_bad_speech(script, terms):
    from slidestudio.speech import parts

    with pytest.raises(ValueError):
        list(parts(script, terms))


@pytest.mark.skipif(os.getenv("TEST_AI") != "1", reason="Requires local Qwen3 VL")
def test_visual_script_worker(studio, tmp_path):
    from slidestudio import authoring

    w = studio
    w.layers[0]["text"] = "EEG measures electrical activity"
    w.layers[0]["size"] = 64
    page = authoring.snapshot(w, w.s, tmp_path / "slide.png")
    page["text"] = ""
    out = []
    run(
        w,
        dict(
            mode="draft",
            pages=[page],
            audience="students",
            language="English",
            seconds=12,
        ),
        lambda scripts, _: out.extend(scripts),
    )
    assert len(out) == 1 and "electr" in out[0].lower()


@pytest.mark.skipif(os.getenv("TEST_AI") != "1", reason="Requires local Kokoro")
def test_real_voice_controls(tmp_path):
    import wave
    from slidestudio.ai import narrate

    lengths = []
    for speed in [0.8, 1.3]:
        file = tmp_path / f"{speed}.wav"
        narrate(
            "EEG [pause 0.5] electrical activity",
            "af_heart",
            file,
            speed,
            "EEG = E E G",
        )
        with wave.open(str(file)) as wav:
            lengths.append(wav.getnframes())
            assert bytes(24000) in wav.readframes(wav.getnframes())
    assert lengths[0] > lengths[1]


def test_teaching_narration_reviews_plan_before_replacing_notes(studio, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QCheckBox, QDialog, QPlainTextEdit, QSpinBox
    from slidestudio import authoring
    from slidestudio.domain import slide

    w = studio
    w.slides[:] = [
        dict(slide(), title="Signals"),
        dict(slide(), title="Filters", notes="Existing note"),
        dict(slide(), title="Applications"),
    ]
    w.refresh()
    w.select(1)
    requested = []

    def worker(editor, request, done):
        assert editor.s["notes"] == "Existing note"
        requested.append(request)
        done([
            "Draft plan\nRecommended duration: 45 seconds"
            if request["task"] == "Teaching plan" else "Spoken draft"
        ], None)

    def review(dialog):
        if dialog.windowTitle().startswith("Draft lecture scripts"):
            dialog.findChild(QCheckBox).setChecked(True)
        elif isinstance(dialog, authoring.Review):
            assert any(
                field.toPlainText() == "Reviewed plan" and field.isReadOnly()
                for field in dialog.findChildren(QPlainTextEdit)
            )
            item, _, script = dialog.rows[0]
            assert item.checkState(0) == Qt.Unchecked
            item.setCheckState(0, Qt.Checked)
            script.setPlainText("Instructor-edited narration")
        else:
            field = dialog.findChild(QPlainTextEdit)
            assert field.toPlainText() == "Draft plan"
            duration = dialog.findChild(QSpinBox)
            assert duration.value() == 45
            duration.setValue(55)
            field.setPlainText("Reviewed plan")
        return QDialog.Accepted

    monkeypatch.setattr(authoring, "run", worker)
    monkeypatch.setattr(QDialog, "exec", review)
    authoring.write(w)
    page = requested[0]["pages"][0]

    assert requested[0]["language"] == "English"
    assert requested[0]["audience"] == "Undergraduate students"
    assert requested[1]["seconds"] == 55
    assert [request["task"] for request in requested] == ["Teaching plan", "Teaching narration"]
    assert requested[1]["plan"] == "Reviewed plan"
    assert page["notes"] == "Existing note"
    assert (page["previous_title"], page["next_title"]) == ("Signals", "Applications")
    assert w.s["notes"] == "Instructor-edited narration"
    assert w.s["previous_notes"] == "Existing note"
    w.history(False)
    assert w.s["notes"] == "Existing note"



@pytest.mark.parametrize("result", [
    "Explain the idea.",
    "Explain the idea.\nRecommended duration: 120 seconds",
])
def test_teaching_plan_duration_fallback(result):
    from slidestudio.teaching_narration import split_plan

    assert split_plan(result) == ("Explain the idea.", 30)


def test_teaching_plan_duration_accepts_a_number_without_units():
    from slidestudio.teaching_narration import split_plan

    assert split_plan("Explain the idea.\nRecommended duration: 25") == ("Explain the idea.", 25)
