"""Fifty individual Kokoro takes with semantic targeting, timed captions and HD export."""

from slidestudio.offline import offline

offline()
from pathlib import Path
import tempfile, time, sys, subprocess
from PySide6.QtWidgets import QApplication
from slidestudio.studio import Studio
from slidestudio import (
    production as prod,
    lecture,
    tools,
    persistence as db,
    publishing,
)
from slidestudio.export import export
from pptx import Presentation

app = QApplication([])
w = Studio()
out = Path(sys.argv[1]).resolve()
start = time.monotonic()
with tempfile.TemporaryDirectory(dir=out.parent) as temp:
    root = Path(temp)
    ppt = Presentation()
    for i in range(1, 51):
        page = ppt.slides.add_slide(ppt.slide_layouts[0])
        page.shapes.title.text = f"Frequency • {i} Hz"
        page.placeholders[1].text = f"Period • {1000 / i:.2f} ms"
        page.notes_slide.notes_text_frame.text = (
            f"Frequency, {i} hertz. Period, {1000 / i:.2f} milliseconds."
        )
    ppt.save(root / "load.pptx")
    tools.deck(root, str(root / "load.pptx"), True)
    w.reset(db.read(root / "manifest.json"), root, True)
    pages = [dict(script=s["notes"], anchors=prod.regions(s)) for s in w.slides]
    results = prod.produce(root, pages, "af_heart", {})
    lecture.add_voices(w, w.slides, root, "af_heart", results)
    db.write(root / "manifest.json", w.data)
    d = db.read(root / "manifest.json")
    assert len(d["slides"]) == 50 and len(d["assets"]) == 50
    assert publishing.subtitles(d).count("-->") == 100
    print(
        "takes done",
        time.monotonic() - start,
        "lasers",
        sum(o["kind"] == "Ink" for s in d["slides"] for o in s["layers"]),
        flush=True,
    )
    export(d, root, out, 720)
    subprocess.run(
        ["ffmpeg", "-xerror", "-v", "error", "-i", str(out), "-f", "null", "-"],
        check=True,
    )
    print(
        "completed",
        time.monotonic() - start,
        "frames",
        sum(s["frames"] for s in d["slides"]),
    )
