"""Exercise a full hour of 1080p timed builds with reproducible sync markers."""

from slidestudio.offline import offline

offline()
from pathlib import Path
import json, subprocess, sys, time, wave, tempfile, math
import numpy as np
from PySide6.QtWidgets import QApplication
from slidestudio import persistence as db, media
from slidestudio.domain import layer, slide, project
from slidestudio.export import export

app = QApplication([])
start = time.monotonic()
source = Path("signal-example")
sample = db.read(source / "manifest.json")
out = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
    root = Path(tmp)
    d = dict(project(), slides=[])
    audio = root / "lesson.wav"
    with wave.open(str(audio), "wb") as f:
        f.setparams((1, 2, 24000, 0, "NONE", "NONE"))
        # A 100 ms burst at the first lit frame of every six-second build.
        # No example audio or installed model is needed on a clean checkout.
        tone = (12000 * np.sin(2 * np.pi * 440 * np.arange(2400) / 24000)).astype("<i2")
        for i in range(12):
            f.writeframes(bytes(48000))
            f.writeframes(tone.tobytes())
            f.writeframes(bytes(2 * (5 * 24000 - len(tone))))
    meta = media.probe(audio)
    key = db.ingest(root, audio, d, meta)
    for n in range(50):
        s = dict(slide(), frames=2160, bg="#10233f", title=f"EEG review • {n + 1:02}")
        d["slides"].append(s)

        def add(kind, text, x, y, w, h, a, b, size, color, **kw):
            s["layers"].append(
                dict(
                    layer(kind, text),
                    x=x,
                    y=y,
                    w=w,
                    h=h,
                    start=a * 30,
                    length=(b - a) * 30,
                    size=size,
                    color=color,
                    **kw,
                )
            )

        add(
            "Text",
            f"NEUROSCIENCE     /     PRACTICE     {n + 1:02}   OF   50",
            135,
            72,
            1600,
            68,
            0,
            72,
            34,
            "#52dfcb",
        )
        for k in range(12):
            page = sample["slides"][k % 3]
            t = 6 * k
            add("Rectangle", "Sync", 0, 0, 96, 96, t + 1, t + 2, 24, "#ffffff")
            add("Text", page["title"], 125, 180, 1690, 110, t, t + 6, 82, "#ffffff")
            lines = page["notes"].replace(". ", ".\n")
            add(
                "Text",
                lines,
                135,
                570,
                1690,
                260,
                t,
                t + 6,
                52,
                "#ebf3ff",
                reveals=[0, 90],
            )
            for j in range(6):
                add(
                    "Rectangle",
                    "Progress",
                    135 + j * 270,
                    917,
                    250,
                    16,
                    t + j,
                    t + 6,
                    24,
                    "#66e2c3",
                )
        for j in range(80):
            y = round(430 - 85 * math.sin(j * 0.31))
            add("Ellipse", "Wave", 140 + j * 20, y, 13, 13, 0, 72, 20, "#52dfcb")
        s["layers"].append(media.clip(meta, key, "Sync tones", 0))
    db.write(root / "manifest.json", d)
    export(
        db.read(root / "manifest.json"),
        root,
        out,
        1080,
        lambda n: (
            print(n, round(time.monotonic() - start, 1), flush=True)
            if n % 10800 == 0
            else None
        ),
        status=lambda m: print(m, flush=True),
    )
    print("Exported", time.monotonic() - start, flush=True)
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
    video, audio = info["streams"][:2]
    assert (
        video["width"],
        video["height"],
        video["nb_frames"],
        video["avg_frame_rate"],
    ) == (1920, 1080, "108000", "30/1")
    assert float(video["duration"]) == float(audio["duration"]) == 3600
    assert len(info["chapters"]) == 50
    assert all(
        float(c["start_time"]) == i * 72
        and c["tags"]["title"] == d["slides"][i]["title"]
        for i, c in enumerate(info["chapters"])
    )
    from check_sync import verify_sync

    verify_sync(out)
    print("Decode passed", time.monotonic() - start)
