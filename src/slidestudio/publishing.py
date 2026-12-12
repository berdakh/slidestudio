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
