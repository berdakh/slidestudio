"""Create a synthetic 50-slide PowerPoint fixture and verify a one-slide rebuild."""

from slidestudio.offline import offline

offline()
from pathlib import Path
import sys, tempfile, subprocess, json
from pptx import Presentation
from slidestudio.course import produce_course
from PySide6.QtWidgets import QApplication

app = QApplication([])
base = Path(sys.argv[1]).resolve()
base.mkdir(exist_ok=False)
deck = Presentation()
for i in range(1, 51):
    page = deck.slides.add_slide(deck.slide_layouts[0])
    page.shapes.title.text = f"Frequency   /   {i} Hz"
    page.placeholders[1].text = f"One period   •   {1000 / i:.2f} ms"
    page.notes_slide.notes_text_frame.text = (
        f"At {i} hertz, each cycle lasts {1000 / i:.2f} milliseconds."
    )
path = base / "Frequency.pptx"
for i in range(2):
    if i:
        deck.slides[
            24
        ].notes_slide.notes_text_frame.text = (
            "At twenty five hertz, a cycle takes forty milliseconds."
        )
    deck.save(path)
    with tempfile.TemporaryDirectory() as tmp:
        result = produce_course(
            Path(tmp),
            [dict(path=str(path))],
            base,
            ["af_heart"],
            speech_settings=dict(terms="Hz = hertz"),
            height=720,
            zoom=True,
            moodle=not i,
            editable=True,
            focus=True,
            movie=not i,
        )[0]
        print(result, flush=True)
        assert result["generated"] == ([25] if i else list(range(1, 51)))
        folder = Path(result["path"])
        if not i:
            first = folder
            assert (folder / "Moodle-SCORM.zip").is_file() and (
                folder / "transcript.txt"
            ).is_file()
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-xerror",
                    "-i",
                    str(folder / "lecture.mp4"),
                    "-f",
                    "null",
                    "-",
                ],
                check=True,
            )
            assert (folder / "lecture.srt").read_text().count("-->") >= 50
        else:

            def hashes(folder):
                d = json.loads((folder / "manifest.json").read_text())
                return [
                    d["assets"][
                        next(o["asset"] for o in s["layers"] if o.get("narration"))
                    ]["sha256"]
                    for s in d["slides"]
                ]

            assert len(result["reused"]) == 49 and all(
                x == y
                for j, (x, y) in enumerate(zip(hashes(first), hashes(folder)))
                if j != 24
            )
            print("Full decode and 49 unchanged narration checks passed")
