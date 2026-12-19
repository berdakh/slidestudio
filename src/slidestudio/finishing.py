"""Local postproduction. Never replace original recordings."""

from copy import deepcopy
import subprocess, re
from .platform_support import media_tool
from . import editing, media


def cut(slide, intervals):
    trial = deepcopy(slide)
    merged = []
    for a, b in sorted(intervals):
        if not (0 <= a < b <= slide["frames"]):
            raise ValueError("Cut is outside slide")
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    for a, b in reversed(merged):
        editing.ripple(trial, a, b)
    for o in trial["layers"]:
        if o.get("narration"):
            o["produced"] = False
            o.pop("times", None)
            o["script"] = ""
    return trial


def enhance(folder, path, offset, frames):
    args = [
        media_tool("ffmpeg"),
        "-nostdin",
        "-v",
        "error",
        "-ss",
        str(offset / 30),
        "-i",
        str(path),
        "-t",
        str(frames / 30),
        "-map",
        "0:a:0",
    ]
    out = folder / "studio.wav"
    filt = (
        "highpass=f=75,afftdn=nr=12:nf=-35:tn=1,loudnorm=I=-16:TP=-1.5:LRA=11,aformat=sample_rates=48000:channel_layouts=stereo,apad,atrim=end_sample="
        + str(frames * 1600)
    )
    subprocess.run(args + ["-af", filt, str(out)], check=True)
    return media.probe(out)


def pauses(path, offset, frames):
    proc = subprocess.run(
        [
            media_tool("ffmpeg"),
            "-nostdin",
            "-hide_banner",
            "-ss",
            str(offset / 30),
            "-i",
            str(path),
            "-t",
            str(frames / 30),
            "-map",
            "0:a:0",
            "-af",
            "silencedetect=noise=-40dB:d=0.65",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    start = None
    result = []
    for mode, time in re.findall(r"silence_(start|end): ([0-9.e+-]+)", proc.stderr):
        n = max(0, min(frames, round(float(time) * 30)))
        if mode == "start":
            start = n
        elif start is not None and n - start > 10:
            result.append([start + 5, n - 5, "Quiet interval"])
            start = None
    return result


def presenter(folder, path, offset, frames):
    """Stream a square, auto-centred FFV1 layer with an alpha channel."""
    import numpy as np
    from . import ai

    model = ai.session(ai.root / "modnet.onnx")
    out = folder / "presenter.mkv"
    source = [
        media_tool("ffmpeg"),
        "-nostdin",
        "-v",
        "error",
        "-ss",
        str(offset / 30),
        "-i",
        str(path),
    ]
    raw = ["-f", "rawvideo", "-s", "384x384"]
    read = source + [
        "-an",
        "-vf",
        "fps=30,scale=384:384:force_original_aspect_ratio=decrease,pad=384:384:(ow-iw)/2:(oh-ih)/2,tpad=stop_mode=clone:stop_duration=1",
        "-frames:v",
        str(frames),
        *raw,
        "-pix_fmt",
        "rgb24",
        "-",
    ]
    write = [
        media_tool("ffmpeg"),
        "-nostdin",
        "-v",
        "error",
        *raw,
        "-pix_fmt",
        "rgba",
        "-r",
        "30",
        "-i",
        "-",
        *source[4:],
        "-map",
        "0:v",
        "-map",
        "1:a:0?",
        "-t",
        str(frames / 30),
        "-c:v",
        "ffv1",
        "-pix_fmt",
        "bgra",
        "-c:a",
        "pcm_s16le",
        str(out),
    ]
    # Keep the matte and automatic crop temporally stable.
    dx = 0
    with (
        subprocess.Popen(read, stdout=subprocess.PIPE) as decoder,
        subprocess.Popen(write, stdin=subprocess.PIPE) as encoder,
    ):
        try:
            for i in range(frames):
                rgb = np.frombuffer(
                    decoder.stdout.read(384 * 384 * 3), dtype=np.uint8
                ).reshape(384, 384, 3)
                tensor = (
                    rgb.transpose(2, 0, 1)[None].astype(np.float32) - 127.5
                ) / 127.5
                alpha = model.run(None, {"input": tensor})[0][0, 0].clip(0, 1)
                yy, xx = np.where(alpha > 0.55)
                if len(xx) > 400:
                    target = np.clip(192 - np.median(xx), -xx.min(), 383 - xx.max())
                    dx = target if i == 0 else 0.85 * dx + 0.15 * target
                rgba = np.dstack([rgb, (255 * alpha).astype(np.uint8)])
                shift = round(dx)
                if shift:
                    rgba = np.roll(rgba, shift, axis=1)
                    if shift > 0:
                        rgba[:, :shift] = 0
                    else:
                        rgba[:, shift:] = 0
                encoder.stdin.write(rgba.tobytes())
                if i % 30 == 0:
                    print(f"Presenter • {i + 1}/{frames}", flush=True)
            encoder.stdin.close()
            if decoder.wait() or encoder.wait():
                raise RuntimeError("Presenter conversion failed")
        finally:
            for proc in (decoder, encoder):
                if proc.poll() is None:
                    proc.kill()
    meta = media.probe(out)
    if abs(meta["frames"] - frames) > 1:
        raise ValueError("Unexpected presenter duration")
    return meta
