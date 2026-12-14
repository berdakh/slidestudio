"""Import a synthetic lecture and verify real-time duration, chapter boundaries and decode."""

import json, sys, subprocess, time, tempfile, wave, math, struct, resource
from pathlib import Path
from pptx import Presentation
from PySide6.QtWidgets import QApplication
from slidestudio import tools, persistence as db, media
from slidestudio.export import export

app = QApplication([])
start = time.monotonic()
out = Path(sys.argv[1]).resolve()
height = int(sys.argv[2])
count, seconds = (30, 60) if height == 2160 else (200, 18 if height in (720,1080) else 54)
with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
    root = Path(tmp)
    deck = Presentation()
    for i in range(count):
        page = deck.slides.add_slide(deck.slide_layouts[0])
        page.shapes.title.text = f"Signal processing   /   {i + 1:03}"
        page.placeholders[1].text = f"Frequency     {i + 1} Hz"
        page.notes_slide.notes_text_frame.text = f"Consider a signal at {i + 1} hertz."
    deck.save(root / "signals.pptx")
    assert tools.deck(root, root / "signals.pptx", True) == count
    d = db.read(root / "manifest.json")
    source = root / "tone.wav"
    with wave.open(str(source), "wb") as f:
        f.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        f.writeframes(
            b"".join(
                struct.pack("<h", int(1200 * math.sin(i * 0.17))) for i in range(16000)
            )
        )
    meta = media.probe(source)
    key = db.ingest(root, source, d, meta)
    for i, s in enumerate(d["slides"]):
        s["frames"] = seconds * 30
        for layer in s["layers"]:
            layer["length"] = seconds * 30
        if i % 20 == 0 or i == count - 1:
            s["layers"].append(media.clip(meta, key, "Cue", 0))
    db.write(root / "manifest.json", d)
    export(
        db.read(root / "manifest.json"),
        root,
        out,
        height,
        lambda n: (
            print(n, round(time.monotonic() - start), flush=True)
            if n % (seconds * 30 * 5) == 0
            else None
        ),
        status=print,
    )
    info = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-show_chapters",
                "-of",
                "json",
                str(out),
            ]
        )
    )
    v, a = info["streams"][:2]
    assert (v["width"], v["height"], int(v["nb_frames"])) == (
        height * 16 // 9,
        height,
        count * seconds * 30,
    )
    assert float(v["duration"]) == float(a["duration"]) == count * seconds
    assert len(info["chapters"]) == count and all(
        float(c["start_time"]) == i * seconds for i, c in enumerate(info["chapters"])
    )
    print(
        "Exported",
        time.monotonic() - start,
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        flush=True,
    )
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-threads",
            "4",
            "-i",
            str(out),
            "-f",
            "null",
            "-",
        ],
        check=True,
    )
    print("Decode passed", time.monotonic() - start)
