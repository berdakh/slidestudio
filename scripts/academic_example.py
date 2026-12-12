"""Produce the portable example with local Kokoro and actual video exports."""

from slidestudio.offline import offline

offline()
from pathlib import Path
from PySide6.QtWidgets import QApplication
from slidestudio import (
    academic as ac,
    course,
    domain,
    persistence as db,
    export,
    lecture,
    production,
)
import sys, tempfile, subprocess

app = QApplication([])
root = Path(sys.argv[1]).resolve()
root.mkdir()
d = ac.new()
d.update(
    name="Signals and systems",
    term="Spring 2027",
    weeks=12,
    start="2027-01-11",
    layout="Laboratory",
)
groups = [
    (
        "Periodic signals",
        [
            (
                "Periodic signal",
                "A sine wave repeats after one period. Watch how every peak has the same height and spacing.",
                "A sine wave repeats after one ____.",
                "period",
            ),
            (
                "Square wave",
                "A square wave switches between two levels. Its sharp transitions distinguish it from the smooth sine wave.",
                "A square wave switches between how many levels?",
                "two",
            ),
            (
                "Superposition",
                "Superposition adds the instantaneous values of two signals. Here a faster oscillation changes the shape of a slower wave.",
                "What principle combines signals by adding their instantaneous values?",
                "superposition",
            ),
        ],
    ),
    (
        "Transient responses",
        [
            (
                "Exponential decay",
                "Exponential decay reduces the amplitude by a constant fraction over equal time intervals.",
                "Exponential decay reduces amplitude by a constant ____ over equal intervals.",
                "fraction",
            ),
            (
                "Damped oscillation",
                "In a damped oscillation the amplitude decreases. The spacing between successive peaks in this example stays constant.",
                "What decreases in a damped oscillation while peak spacing stays constant?",
                "amplitude",
            ),
            (
                "Gaussian pulse",
                "A Gaussian pulse is symmetric about its center. It has a single peak.",
                "A Gaussian pulse is ____ about its center.",
                "symmetric",
            ),
        ],
    ),
    (
        "Frequency and modulation",
        [
            (
                "Chirp",
                "In this chirp the frequency increases. The peaks get closer together from left to right.",
                "Which quantity increases as the peaks of this chirp get closer?",
                "frequency",
            ),
            (
                "Amplitude modulation",
                "Amplitude modulation varies the height of a carrier wave. The slower envelope controls the peak amplitude.",
                "What is the slower curve that controls the carrier amplitude called?",
                "envelope",
            ),
            (
                "Logistic growth",
                "Logistic growth slows as it approaches an upper limit. The curve has a characteristic S shape.",
                "Logistic growth slows as it approaches an upper ____.",
                "limit",
            ),
        ],
    ),
]
for i, (title, pages) in enumerate(groups):
    item = ac.add(root, d, 1 + 2 * i, title)
    dest = ac.folder(root, item)
    data = domain.project()
    data.update(title=title, slides=[])
    for name, notes, q, a in pages:
        _, layers = course.diagram(name, 150)
        data["slides"].append(
            dict(
                domain.slide(),
                title=name,
                frames=150,
                notes=notes,
                bg="#102344",
                layers=layers,
            )
        )
        d["questions"].append(
            dict(
                lesson=item["id"],
                slide=len(data["slides"]),
                prompt=q,
                answer=a,
                approved=True,
            )
        )
    db.write(dest / "manifest.json", data)
    with tempfile.TemporaryDirectory() as temp:
        stage = Path(temp) / "result"
        db.prepare(stage)
        report = course.build(
            dict(path=str(dest / "manifest.json")),
            Path(temp),
            stage,
            None,
            "af_heart",
            {},
            focus=False,
            height=720,
        )
        import shutil

        shutil.copytree(stage, dest, dirs_exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(dest / "lecture.mp4"),
            "-f",
            "null",
            "-",
        ],
        check=True,
    )
    print(report, flush=True)
    ac.save(root, d)
ac.package(root, d, root.parent / "SlideStudio-1.4-SCORM.zip")
(root.parent / "SlideStudio-1.4-Questions.xml").write_bytes(ac.quiz(d))
