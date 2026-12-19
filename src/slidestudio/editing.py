"""Single-slide timeline operations. Source times and durations are integer frames."""

from copy import deepcopy
from .platform_support import media_tool
from .domain import uid
from .media import split


def linked(layers, o):
    return [
        q for q in layers if q is o or (o.get("group") and o["group"] == q.get("group"))
    ]


def move_group(layers, o, delta, frames):
    targets = linked(layers, o)
    if any(q["locked"] for q in targets):
        return 0
    shift = max(
        -min(q["start"] for q in targets),
        min(delta, frames - max(q["start"] + q["length"] for q in targets)),
    )
    for q in targets:
        q["start"] += shift
    return shift


def cut_group(s, o, t):
    targets = linked(s["layers"], o)
    if any(q["locked"] for q in targets):
        raise ValueError("Unlock linked clips before splitting.")
    if not o["start"] < t < o["start"] + o["length"]:
        raise ValueError("Position playhead inside a clip.")
    new = uid() if o.get("group") else ""
    for q in targets:
        if q["start"] >= t:
            q["group"] = new
        elif t < q["start"] + q["length"]:
            other = split(q, t)
            other["group"] = new
            s["layers"].insert(s["layers"].index(q) + 1, other)
            if q is o:
                selected = other
    return s["layers"].index(selected)


def ripple(s, start, end):
    if not 0 <= start < end <= s["frames"] or end - start == s["frames"]:
        raise ValueError("Select a shorter interval.")
    size = end - start
    result = []
    for source in s["layers"]:
        o = deepcopy(source)
        first = o["start"]
        last = first + o["length"]
        if o.get("deck") and first == 0:
            o["length"] = max(1, s["frames"] - size)
            result.append(o)
        elif last <= start:
            result.append(o)
        elif o["locked"]:
            raise ValueError("Unlock affected clips before ripple delete.")
        elif first >= end:
            o["start"] -= size
            result.append(o)
        else:
            if first < start:
                result.append(dict(o, length=start - first))
            if last > end:
                result.append(
                    dict(
                        o,
                        id=uid() if first < start else o["id"],
                        start=start,
                        length=last - end,
                        offset=o["offset"] + end - first,
                    )
                )
    s.update(layers=result, frames=s["frames"] - size)
    s["markers"] = [
        dict(m, time=m["time"] - size if m["time"] >= end else m["time"])
        for m in s.get("markers", [])
        if not start <= m["time"] < end
    ]


def envelope(o, elapsed):
    value = 1.0
    for key, n in [("fade_in", elapsed), ("fade_out", o["length"] - elapsed)]:
        if o.get(key):
            value *= max(0, min(1, n / min(o[key], o["length"])))
    return value


def mix_fades(o):
    parts = []
    for key, direction in [("fade_in", "in"), ("fade_out", "out")]:
        n = min(o.get(key, 0), o["length"])
        if n:
            parts.append(
                f"afade=t={direction}:ss={(0 if direction == 'in' else o['length'] - n) * 1600}:ns={n * 1600}"
            )
    return "".join("," + item for item in parts)


def allowed(s, o):
    return o.get("solo") or not any(q.get("solo") for q in s["layers"])


def add_key(o, t):
    frame = t - o["start"] + o["offset"]
    if not o["start"] <= t < o["start"] + o["length"]:
        raise ValueError("Move the playhead inside the clip first.")
    key = {k: o[k] for k in ("x", "y", "w", "h", "rotation")}
    key.update(time=frame, opacity=o.get("opacity", 100))
    o["keys"] = sorted(
        [q for q in o.get("keys", []) if q["time"] != frame] + [key],
        key=lambda q: q["time"],
    )


def evaluate(o, t):
    keys = o.get("keys")
    if not keys:
        return o
    frame = t - o["start"] + o["offset"]
    a = keys[0]
    b = keys[-1]
    for q in keys:
        if q["time"] <= frame:
            a = q
        if q["time"] >= frame:
            b = q
            break
    f = (frame - a["time"]) / max(1, b["time"] - a["time"])
    curve = o.get("curve")
    if curve == "Smooth":
        f = f * f * (3 - 2 * f)
    elif curve == "Ease in":
        f = f * f
    elif curve == "Ease out":
        f = 1 - (1 - f) ** 2
    elif curve == "Hold":
        f = 0
    return dict(
        o,
        **{
            k: round(a[k] + (b[k] - a[k]) * f)
            for k in ("x", "y", "w", "h", "rotation", "opacity")
        },
    )


def speed_copy(folder, path, kind, offset, length, speed, audio):
    import subprocess

    if speed not in (0.5, 0.75, 1.25, 1.5, 2.0):
        raise ValueError("Unsupported speed")
    name = "Speed.mp4" if kind == "Video" else "Speed.wav"
    cmd = [
        media_tool("ffmpeg"),
        "-v",
        "error",
        "-ss",
        str(offset / 30),
        "-t",
        str(length / 30),
        "-i",
        path,
    ]
    if kind == "Video":
        cmd += [
            "-map",
            "0:v:0",
            "-vf",
            f"setpts=(PTS-STARTPTS)/{speed},fps=30,pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v",
            "libx264",
            "-threads",
            "3",
            "-pix_fmt",
            "yuv420p",
        ]
    if audio:
        cmd += ["-map", "0:a:0", "-af", f"atempo={speed}"]
    else:
        cmd += ["-an"]
    subprocess.run([*cmd, str(folder / name)], check=True)
    return name
