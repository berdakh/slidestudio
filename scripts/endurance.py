"""Reproducible hour-long through-the-editor export with 50 real PPTX pages."""

from slidestudio.offline import offline

offline()
import json, sys, time, tempfile, subprocess, resource, wave
from pathlib import Path
from pptx import Presentation
from PySide6.QtWidgets import QApplication
from slidestudio import tools, persistence as db, media
from slidestudio.export import export
from slidestudio.studio import Studio

app = QApplication([])
start = time.monotonic()


def report(label):
    stats = [
        resource.getrusage(i) for i in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)
    ]
    print(
        label,
        round(time.monotonic() - start, 2),
        "s elapsed",
        [(round(r.ru_utime + r.ru_stime, 2), r.ru_maxrss) for r in stats],
        "CPU seconds / peak KiB (self, children)",
        flush=True,
    )


out = Path(sys.argv[1]).resolve()
height = int(sys.argv[2]) if len(sys.argv) > 2 else 720
with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
    root = Path(tmp)
    deck = Presentation()
    for n in range(1, 51):
        slide = deck.slides.add_slide(deck.slide_layouts[0])
        slide.shapes.title.text = f"Signal analysis • {n:02}"
        slide.placeholders[1].text = f"Frequency = {n} Hz\nPeriod = {1000 / n:.2f} ms"
        slide.notes_slide.notes_text_frame.text = f"Signal number {n}"
    path = root / "Signals.pptx"
    deck.save(path)
    assert tools.deck(root, str(path), True) == 50
    manifest = root / "manifest.json"
    d = db.read(manifest)
    # Exercise continuous audio with a repeated recording in each chapter.
    wav = next(Path("beamer-example/assets").glob("*.wav"))
    with wave.open(str(wav)) as f:
        audio = f.readframes(f.getnframes())
        size = 72 * f.getframerate() * f.getsampwidth() * f.getnchannels()
        with wave.open(str(root / "sample.wav"), "wb") as target:
            target.setparams(f.getparams())
            target.writeframes((audio * (1 + size // len(audio)))[:size])
    wav = root / "sample.wav"
    meta = media.probe(wav)
    key = db.ingest(root, wav, d, meta)
    for s in d["slides"]:
        s["frames"] = 2160
        for o in s["layers"]:
            o["length"] = 2160
        s["layers"].append(media.clip(meta, key, "Audio load", 0))
    db.write(manifest, d)
    w = Studio()
    w.reset(db.read(manifest), root, True)
    w.show()
    for i in range(50):
        w.nav.setCurrentRow(i)
        app.processEvents()
        assert w.s["notes"] == f"Signal number {i + 1}"
        w.canvas.grab()
    assert w.data == d
    report("50 slides imported, saved, reopened and displayed")
    export(
        d,
        root,
        out,
        height,
        lambda n: report(str(n)) if n % 10800 == 0 else None,
        status=lambda message: print(message, flush=True),
    )
    report("Export complete")
    probe = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_chapters",
                "-show_streams",
                "-of",
                "json",
                str(out),
            ]
        )
    )
    assert len(probe["chapters"]) == 50
    for j, c in enumerate(probe["chapters"]):
        assert abs(float(c["start_time"]) - 72 * j) < 0.002
        assert c["tags"]["title"] == d["slides"][j]["title"]
    for st in probe["streams"]:
        if st["codec_type"] in ["audio", "video"]:
            print(st["codec_name"], st["duration"], st["nb_frames"], flush=True)
            assert abs(float(st["duration"]) - 3600) < 0.04
            if st["codec_type"] == "video":
                assert (
                    st["height"] == height
                    and st["width"] == height * 16 // 9
                    and st["avg_frame_rate"] == "30/1"
                )
                assert int(st["nb_frames"]) == 108000
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(out),
            "-map",
            "0:v",
            "-map",
            "0:a",
            "-f",
            "null",
            "-",
        ],
        check=True,
    )
    report("Full decode complete")
