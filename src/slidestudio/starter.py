"""Build a fresh editable tutorial from generated sound and waveform video."""

from pathlib import Path
from tempfile import TemporaryDirectory
import math, wave, subprocess, struct
from .platform_support import media_tool
from . import domain, persistence as db, media


def create(root):
    data = domain.project()
    data.update(title="See the sound", slides=[])
    for index, (title, body, notes) in enumerate(
        [
            (
                "See the sound",
                "Double-click this text to make it yours.",
                "Press Play to hear four notes. Try dragging this title, then use Ctrl+Z to undo.",
            ),
            (
                "A melody in motion",
                "Right-click the video to detach its audio.",
                "Press Play. The waveform follows the sound. Drag the clip or resize it using the corner handles.",
            ),
            (
                "Your turn",
                "Add a new slide, then paste an image.",
                "Try New Slide at the top right. Right-click a thumbnail to duplicate or export it. Use Ctrl+Shift+S to save a copy.",
            ),
        ],
        1,
    ):
        s = domain.slide()
        s.update(title=title, bg="#1c1c1c", frames=150, notes=notes)

        def label(text, y, size, color):
            s["layers"].append(
                dict(
                    domain.layer(text=text),
                    x=126,
                    y=y,
                    w=1670,
                    h=size + 55,
                    length=150,
                    size=size,
                    color=color,
                )
            )

        label(f"SLIDESTUDIO     /     {index:02d}     OF     03", 65, 32, "#66e0be")
        label(title, 182 if index == 2 else 317, 92, "#fafafa")
        label(body, 882 if index == 2 else 538, 48, "#dedede")
        s["layers"].append(
            dict(
                domain.layer("Rectangle", "Accent"),
                x=126,
                y=162,
                w=148,
                h=8,
                length=150,
                color="#66e0be",
            )
        )
        data["slides"].append(s)
    with TemporaryDirectory() as tmp:
        audio = Path(tmp) / "Four notes.wav"
        with wave.open(str(audio), "wb") as f:
            f.setparams((1, 2, 24000, 0, "NONE", "NONE"))
            for freq in (261.63, 329.63, 392, 523.25):
                samples = bytearray()
                for i in range(30000):
                    t = i / 24000
                    amp = min(1, t * 30) * math.exp(-3 * t) * min(1, (1.25 - t) * 12)
                    samples += struct.pack(
                        "<h", int(7600 * amp * math.sin(math.tau * freq * t))
                    )
                f.writeframes(samples)
        video = Path(tmp) / "Waveform.mp4"
        subprocess.run(
            [
                media_tool("ffmpeg"),
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(audio),
                "-filter_complex",
                "[0:a]showwaves=s=800x280:mode=line:colors=0x66e0be:r=30:scale=sqrt,format=yuv420p[v]",
                "-map",
                "[v]",
                "-map",
                "0:a",
                "-r",
                "30",
                "-t",
                "5",
                "-c:v",
                "libx264",
                "-threads",
                "2",
                "-preset",
                "veryfast",
                "-c:a",
                "aac",
                str(video),
            ],
            check=True,
            timeout=45,
        )
        for s, path in zip(data["slides"], (audio, video)):
            meta = media.probe(path)
            key = db.ingest(root, path, data, meta)
            clip = media.clip(meta, key, path.stem, 0)
            clip["length"] = min(150, clip["length"])
            if path == video:
                clip.update(x=126, y=352, w=1440, h=504)
            s["layers"].append(clip)
    db.check_assets(root, data)
    return data


def open_sample(w):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    if not w.confirm():
        return
    w.stop()
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        root = db.draft()
        data = create(root)
        w.reset(data, root, False)
        w.dirty = True
        w.statusBar().showMessage(
            "Press Play to hear the melody. Save a copy with Ctrl+Shift+S."
        )
    except Exception as ex:
        w.error(str(ex))
    finally:
        QApplication.restoreOverrideCursor()
