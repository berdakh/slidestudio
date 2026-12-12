import av, json, subprocess
from PySide6.QtGui import QImage
from .domain import layer, uid


def probe(path):
    info = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                str(path),
            ]
        )
    )
    streams = info["streams"]
    v = next(
        (
            s
            for s in streams
            if s["codec_type"] == "video" and not s["disposition"]["attached_pic"]
        ),
        None,
    )
    return dict(
        audio=any(s["codec_type"] == "audio" for s in streams),
        width=v["width"] if v else 0,
        height=v["height"] if v else 0,
        frames=max(1, round(float(info["format"]["duration"]) * 30)),
    )


def clip(meta, key, name, start):
    o = layer("Video" if meta["width"] else "Audio", name)
    o.update(asset=key, start=start, length=meta["frames"])
    if meta["width"]:
        scale = min(1920 / meta["width"], 1080 / meta["height"])
        o.update(
            x=0,
            y=0,
            w=max(1, round(scale * meta["width"])),
            h=max(1, round(scale * meta["height"])),
        )
    return o


def split(o, t):
    delta = t - o["start"]
    if not 0 < delta < o["length"]:
        raise ValueError("Position playhead inside a clip")
    other = dict(
        o, id=uid(), start=t, length=o["length"] - delta, offset=o["offset"] + delta
    )
    o["length"] = delta
    return other


class Decoder:
    def __init__(self):
        self.sources = {}

    def clear(self):
        for source in self.sources.values():
            source[0].close()
        self.sources.clear()

    def __call__(self, path, t):
        try:
            if path not in self.sources:
                if len(self.sources) >= 3:
                    self.sources.pop(next(iter(self.sources)))[0].close()
                c = av.open(str(path))
                v = c.streams.video[0]
                v.thread_count = 2
                self.sources[path] = [c, v, None, None, None]
            state = self.sources[path]
            c, v, frames, last, nxt = state
            target = (v.start_time or 0) + int(t / 30 / v.time_base)
            if (
                last is None
                or target < last.pts
                or (target - last.pts) * v.time_base > 1
            ):
                c.seek(target, stream=v)
                frames = c.decode(v)
                last = next(frames)
                nxt = next(frames, None)
            while nxt is not None and nxt.pts <= target:
                last = nxt
                nxt = next(frames, None)
            state[2:] = frames, last, nxt
            f = last.reformat(format="rgba")
            return QImage(
                bytes(f.planes[0]),
                f.width,
                f.height,
                f.planes[0].line_size,
                QImage.Format_RGBA8888,
            ).copy()
        except Exception:
            return QImage()


def audible(o, meta):
    return bool(
        meta.get("audio") and not (o["hidden"] or o["mute"] or o.get("detached"))
    )
