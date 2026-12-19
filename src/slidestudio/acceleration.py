"""Probe encoders with a real short H.264 encode at the requested resolution."""

from pathlib import Path
from .platform_support import media_tool
import subprocess
from functools import lru_cache

NAMES = {
    "auto": "Automatic",
    "nvenc": "NVIDIA NVENC",
    "qsv": "Intel Quick Sync",
    "vaapi": "VA-API",
    "cpu": "CPU • x264",
}


def devices():
    return sorted(
        str(p) for p in Path("/dev/dri").glob("renderD*") if p.is_char_device()
    )


def encoding(key, device="", stride=1):
    filters = ["format=yuv420p" if key == "cpu" else "format=nv12"]
    if stride > 1:
        filters.append("fps=30")
    before = []
    if key == "vaapi":
        if not device:
            raise ValueError("No VA-API render device")
        before = ["-vaapi_device", device]
        filters.append("hwupload")
    if key == "qsv" and device:
        before = ["-qsv_device", device]
    codec = {
        "cpu": [
            "libx264",
            "-threads",
            "4",
            "-preset",
            "ultrafast" if stride > 1 else "veryfast",
        ],
        "nvenc": [
            "h264_nvenc",
            "-preset",
            "p4",
            "-rc",
            "vbr",
            "-cq",
            "20",
            "-b:v",
            "0",
        ],
        "qsv": ["h264_qsv", "-global_quality", "21"],
        "vaapi": ["h264_vaapi", "-qp", "21"],
    }[key]
    return before, ["-vf", ",".join(filters), "-c:v", *codec]


def check(key, device, height):
    before, after = encoding(key, device)
    cmd = [
        media_tool("ffmpeg"),
        "-nostdin",
        "-v",
        "error",
        *before,
        "-f",
        "lavfi",
        "-i",
        f"color=s={height * 16 // 9}x{height}:r=30",
        "-frames:v",
        "4",
        *after,
        "-f",
        "null",
        "-",
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        if result.returncode:
            return result.stderr.strip()[:360] or "Encoder failed"
    except (OSError, subprocess.TimeoutExpired) as exc:
        return str(exc)
    return ""


@lru_cache(8)
def probes(height):
    nodes = devices()
    rows = []
    for key in ("nvenc", "qsv", "vaapi", "cpu"):
        if key in ("vaapi", "qsv") and not nodes:
            rows.append((key, "", "No render device"))
            continue
        if (
            key == "nvenc"
            and not Path("/dev/nvidiactl").exists()
            and not Path("/dev/dxg").exists()
        ):
            rows.append((key, "", "No NVIDIA device"))
            continue
        for device in (nodes or [""]) if key in ("vaapi", "qsv") else [""]:
            rows.append((key, device, check(key, device, height)))
    return tuple(rows)


def choose(mode, height):
    if mode == "cpu":
        return ("cpu", "")
    for key, node, error in probes(height):
        if not error and (mode == "auto" or key == mode):
            return key, node
    if mode == "auto":
        return "cpu", ""
    raise RuntimeError(
        f"{NAMES[mode]} could not encode {height}p. Select Automatic or CPU."
    )
