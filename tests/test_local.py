import os
import pytest
from slidestudio.studio import Studio
from slidestudio.assistant_ui import apply_motion, captions, run
from slidestudio import persistence as db
from slidestudio.export import export
from slidestudio.media import Decoder, probe
from slidestudio.domain import layer
from pathlib import Path


@pytest.fixture
def editor(qtbot, tmp_path):
    w = Studio()
    qtbot.addWidget(w)
    w.confirm = lambda: True
    w.root = tmp_path / "lecture"
    w.saved = True
    w.error = lambda msg: pytest.fail(str(msg))
    yield w
    w.dirty = False


def test_timing(editor, tmp_path):
    w = editor
    w.obj.update(start=10, length=20)
    captions(w, [[0, 10, "Hello"], [10, 80, "World"]])
    assert [(o["start"], o["length"]) for o in w.layers[1:]] == [(10, 10), (20, 10)]
    w.history(False)
    assert len(w.layers) == 1
    w.layers.clear()
    w.layers.append(dict(layer("Rectangle"), x=0, y=0, w=1920, h=1080, color="#ff0000"))
    w.index = 0
    w.s["frames"] = 30
    apply_motion(w, "fade")
    path = tmp_path / "test.mp4"
    export(w.data, w.root, path, 720)
    decoder = Decoder()
    assert decoder(path, 0).pixelColor(20, 20).green() > 240
    assert decoder(path, 28).pixelColor(20, 20).green() < 10


def test_integrity(editor, tmp_path):
    w = editor
    path = tmp_path / "demo.png"
    path.write_bytes(b"original")
    key = db.ingest(w.root, path, w.data, {})
    w.obj.update(kind="Image", asset=key)
    assert db.check_assets(w.root, w.data) == 1
    asset = w.root / w.data["assets"][key]["path"]
    asset.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        export(w.data, w.root, tmp_path / "failed.mp4")
    asset.unlink()
    with pytest.raises(ValueError, match="Missing"):
        db.check_assets(w.root, w.data)


@pytest.mark.skipif(
    os.getenv("TEST_AI") != "1", reason="Run TEST_AI=1 after installing models"
)
def test_live_ai(editor, tmp_path):
    w = editor
    w.s.update(bg="#112443", frames=180, title="Neuroscience")
    w.obj.update(text="Reading EEG", color="#ffffff", size=128, y=230)
    run(
        w,
        dict(mode="motion", prompt="fade in slowly"),
        lambda effect, _: apply_motion(w, effect),
    )
    assert w.obj["motion"] == "fade"
    for i in range(48):
        import math

        h = int(60 + 160 * abs(math.sin(i * 0.27) * math.cos(i * 0.51)))
        w.layers.append(
            dict(
                layer("Rectangle", ""),
                x=140 + i * 34,
                y=652 - h // 2,
                w=15,
                h=h,
                color="#5cdac7",
                motion="pulse",
            )
        )
    run(
        w,
        dict(
            mode="voice",
            voice="af_heart",
            text="Welcome to the lecture. Today we will explore how the brain produces electrical signals.",
        ),
        lambda _, p: w.attach(p / "Narration.wav", 0),
    )
    assert w.obj["kind"] == "Audio"
    path = w.root / w.data["assets"][w.obj["asset"]]["path"]
    run(
        w,
        dict(mode="captions", path=str(path), offset=0, frames=w.obj["length"]),
        lambda x, _: captions(w, x),
    )
    assert "brain" in " ".join(o["text"] for o in w.layers if o.get("caption")).lower()
    assert w.save()
    out = Path(os.getenv("DEMO_PATH", tmp_path / "out.mp4"))
    export(db.read(w.root / "manifest.json"), w.root, out, 720)
    assert probe(out)["audio"]
