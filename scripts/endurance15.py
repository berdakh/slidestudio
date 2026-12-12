"""Exercise a two-hour run of 720p timed builds using the saved Kokoro example."""

from slidestudio.offline import offline

offline()
from pathlib import Path
import json, subprocess, sys, time, wave, tempfile, math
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
        for i in range(12):
            s = sample["slides"][i % 3]
            voice = next(o for o in s["layers"] if o.get("narration"))
            with wave.open(
                str(source / sample["assets"][voice["asset"]]["path"]), "rb"
            ) as src:
                assert src.getparams()[:3] == (1, 2, 24000)
                f.writeframes(src.readframes(src.getnframes()))
                f.writeframes(bytes(2 * (6 * 24000 - src.getnframes())))
    meta = media.probe(audio)
    key = db.ingest(root, audio, d, meta)
    for n in range(100):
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
            f"NEUROSCIENCE     /     PRACTICE     {n + 1:02}   OF   100",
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
        s["layers"].append(media.clip(meta, key, "Kokoro", 0))
    db.write(root / "manifest.json", d)
    export(
        db.read(root / "manifest.json"),
        root,
        out,
        720,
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
    ) == (1280, 720, "216000", "30/1")
    assert float(video["duration"]) == float(audio["duration"]) == 7200
    assert len(info["chapters"]) == 100
    assert all(
        float(c["start_time"]) == i * 72
        and c["tags"]["title"] == d["slides"][i]["title"]
        for i, c in enumerate(info["chapters"])
    )
    subprocess.run(
        ["ffmpeg", "-v", "error", "-xerror", "-i", str(out), "-f", "null", "-"],
        check=True,
    )
    print("Decode passed", time.monotonic() - start)
