"""Shared frame clock for navigation, FFmetadata and subtitles."""

import re


def chapters(data):
    start = 0
    for n, s in enumerate(data["slides"], 1):
        end = start + s["frames"]
        yield start, end, " ".join(s["title"].split()) or f"Slide {n}"
        start = end


def metadata(data):
    rows = [";FFMETADATA1"]
    for a, b, title in chapters(data):
        title = re.sub(r"([\\;=#])", r"\\\1", title)
        rows.extend(
            ["[CHAPTER]", "TIMEBASE=1/30", f"START={a}", f"END={b}", "title=" + title]
        )
    return "\n".join(rows) + "\n"


def stamp(frame):
    seconds, millis = divmod((frame * 1000 + 15) // 30, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def timestamps(data):
    return "".join(f"{stamp(a)[:8]}  {title}\n" for a, _, title in chapters(data))


def subtitles(data):
    cues = []
    for (base, end, _), s in zip(chapters(data), data["slides"]):
        for o in s["layers"]:
            if o.get("caption") and not o["hidden"] and o["text"].strip():
                a = base + o["start"]
                b = min(a + o["length"], end)
                if b > a:
                    cues.append((a, b, " ".join(o["text"].split())))
    return "".join(
        f"{i}\n{stamp(a)} --> {stamp(b)}\n{text}\n\n"
        for i, (a, b, text) in enumerate(sorted(cues), 1)
    )


def delivery(data, parent, title):
    import tempfile
    from pathlib import Path
    from html import escape

    name = re.sub(r"[^\w .-]", "_", title).strip(" .")[:75] or "Lecture"
    dest = Path(tempfile.mkdtemp(prefix=name + "-", dir=parent))
    (dest / "chapters.txt").write_text(timestamps(data))
    # Keep chapter boundaries on distinct seconds, and avoid sub-ten-second sections.
    markers = []
    total = sum(s["frames"] for s in data["slides"]) // 30
    for start, _, label in chapters(data):
        sec = start // 30
        if not markers or sec - markers[-1][0] >= 10 and total - sec >= 10:
            markers.append((sec, label))
    (dest / "youtube.txt").write_text(
        "".join(f"{stamp(sec * 30)[:8]} {label}\n" for sec, label in markers)
    )
    srt = subtitles(data)
    if srt:
        (dest / "lecture.srt").write_text(srt)
        vtt = re.sub(
            r"(\d\d:\d\d:\d\d),(\d{3})",
            r"\1.\2",
            escape(srt, quote=False).replace("--&gt;", "-->"),
        )
        (dest / "lecture.vtt").write_text("WEBVTT\n\n" + vtt)
        (dest / "transcript.txt").write_text(
            "\n".join(
                " ".join(cue.splitlines()[2:]) for cue in srt.strip().split("\n\n")
            )
        )
    return dest
