"""Frame-accurate camera moves and single-lecture course delivery."""

import tempfile, shutil
from pathlib import Path
from . import academic, publishing, persistence as db
from .domain import uid


def direct(s):
    for o in s["layers"]:
        if o.get("tool") == "Laser" and o.get("auto"):
            o["zoom"] = 1.13


def camera(s, t):
    for o in s["layers"]:
        if o.get("zoom") and o.get("points") and not o["hidden"]:
            k = t - o["start"]
            if 0 <= k < o["length"]:
                _, x, y = o["points"][-1]
                u = min(1, k / 12, (o["length"] - 1 - k) / 12)
                z = (min(1.6, max(1, o["zoom"])) - 1) * u * u * (3 - 2 * u)
                return (1 + z, -z * max(0, min(x, 1920)), -z * max(0, min(y, 1080)))
    return (1, 0, 0)


def deliver(dest, data):
    text = publishing.subtitles(data)
    if not text:
        raise ValueError("Select script or Whisper captions for Moodle delivery.")
    transcript = "\n\n".join(
        s["title"]
        + "\n"
        + " ".join(
            o["text"].strip()
            for o in sorted(s["layers"], key=lambda o: o["start"])
            if o.get("caption") and not o["hidden"]
        )
        for s in data["slides"]
    )
    db.atomic_text(dest / "transcript.txt", transcript)
    # Isolate the SCORM packager from project files and instructor notes.
    with tempfile.TemporaryDirectory(dir=dest) as stage:
        root = Path(stage)
        course = academic.new()
        title = data["title"].strip() or "Lecture"
        item = dict(id=uid(), title=title, week=1)
        course.update(name=title, items=[item])
        lesson = academic.folder(root, item)
        lesson.mkdir(parents=True)
        db.write(lesson / "manifest.json", data)
        try:
            (lesson / "lecture.mp4").hardlink_to(dest / "lecture.mp4")
        except OSError:
            shutil.copyfile(dest / "lecture.mp4", lesson / "lecture.mp4")
        academic.package(root, course, dest / "Moodle-SCORM.zip")
