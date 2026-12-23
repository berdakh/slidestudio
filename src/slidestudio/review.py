from .platform_support import media_tool
from .speech import outdated
from pathlib import Path
import os, sys, shutil, subprocess, platform, hashlib
from importlib.metadata import version, PackageNotFoundError
from .media import audible
from .editing import allowed


def diagnostics(folder_path):
    from .capture import devices

    report = [
        platform.platform(),
        f"Python {platform.python_version()} • {os.cpu_count()} logical CPUs",
        f"Display • {os.getenv('XDG_SESSION_TYPE', 'unknown')}",
        f"Project disk • {shutil.disk_usage(folder_path).free / 2**30:.1f} GiB available",
    ]
    report.append(
        f"Memory • {os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE') / 2**30:.1f} GiB"
    )
    gpus = [
        p.name
        for p in Path("/dev/dri").glob("renderD*")
        if os.access(p, os.R_OK | os.W_OK)
    ]
    report.append("GPU render devices • " + (", ".join(gpus) or "none accessible"))
    for name in (
        "PySide6",
        "av",
        "pypdfium2",
        "python-pptx",
        "matplotlib",
        "kokoro-onnx",
        "faster-whisper",
        "onnxruntime",
        "manim",
    ):
        try:
            status = version(name)
        except PackageNotFoundError:
            status = "missing"
        report.append(name + " • " + status)
    for name in ("ffmpeg", "ffprobe", "soffice", "pactl"):
        report.append(name + " • " + (shutil.which(media_tool(name)) or "missing"))
    try:
        enc = subprocess.check_output(
            [media_tool("ffmpeg"), "-hide_banner", "-encoders"], text=True, timeout=6
        )
        for codec in ("libx264", "aac"):
            report.append(codec + " • " + ("available" if codec in enc else "missing"))
        subprocess.run(
            [
                media_tool("ffmpeg"),
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=s=160x90:r=30:d=0.3",
                "-f",
                "lavfi",
                "-i",
                "sine=duration=0.3",
                "-c:v",
                "libx264",
                "-c:a",
                "aac",
                "-f",
                "null",
                "-",
            ],
            check=True,
            capture_output=True,
            timeout=10,
        )
        report.append("Synthetic H.264/AAC encode • passed")
        for k, v in devices("1280x720").items():
            report.append(k + " • " + (", ".join(v) or "no devices found"))
    except (OSError, subprocess.SubprocessError) as e:
        report.append(str(e))
    report.append(
        "Device detection does not verify permissions or sync. Wayland requires ScreenCast and PipeWire."
    )
    from .wayland import missing

    absent = missing()
    report.append(
        "Wayland • "
        + (
            "Missing " + ", ".join(absent)
            if absent
            else "GStreamer ready. Portal approval needed for each take."
        )
    )
    return "\n".join(report)


def audio_report(data, root, s):
    import numpy as np
    from .export import mix

    args = [
        media_tool("ffmpeg"),
        "-nostdin",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=s=16x16:d=0.1",
    ]
    filters = mix(dict(data, slides=[s]), root, args, s["frames"])
    args += [
        "-filter_complex",
        ";".join(filters),
        "-map",
        "[m]",
        "-ac",
        "2",
        "-ar",
        "48000",
        "-f",
        "f32le",
        "pipe:1",
    ]
    peak = 0
    quiet = longest = 0
    with subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    ) as proc:
        while block := proc.stdout.read(38400):
            level = float(np.max(np.abs(np.frombuffer(block, dtype="<f4"))))
            peak = max(peak, level)
            quiet = quiet + len(block) if level < 0.003 else 0
            longest = max(longest, quiet)
        if proc.wait():
            raise ValueError("Audio decode failed")
    return peak, longest / 384000


def inspect(data, root, deep=False):
    root = Path(root)
    issues = []
    checked = {}
    for i, s in enumerate(data["slides"]):

        def flag(message, n=-1, kind="Review"):
            issues.append((i, n, kind, message))

        sounds = captions = 0
        broken = False
        for j, o in enumerate(s["layers"]):
            if o["hidden"]:
                continue
            key = o["asset"]
            meta = data["assets"].get(key, {})
            if key:
                if key not in checked:
                    path = root / meta["path"]
                    issue = ""
                    if (
                        not path.is_file()
                        or path.is_symlink()
                        or path.parent.is_symlink()
                    ):
                        issue = "Missing or unsafe media"
                    elif deep:
                        with path.open("rb") as f:
                            if (
                                hashlib.file_digest(f, "sha256").hexdigest()
                                != meta["sha256"]
                            ):
                                issue = "Media changed after import"
                    checked[key] = issue
                if checked[key]:
                    flag(checked[key] + " • " + meta["name"], j, "Error")
                    broken = True
                if (
                    meta.get("frames")
                    and o["offset"] + o["length"] > meta["frames"] + 1
                ):
                    flag("Clip exceeds source duration", j)
            if o["start"] >= s["frames"]:
                flag("Layer starts after slide ends", j)
                continue
            if o["start"] + o["length"] > s["frames"]:
                flag("Layer cut off at slide end", j)
            if outdated(o, s, data):
                flag("Narration script changed", j)
            if allowed(s, o) and audible(o, meta) and o["gain"] > 0:
                sounds += 1
            if o.get("caption"):
                captions += 1
            if o["kind"] == "Text" and (
                min(o["x"], o["y"]) < 0
                or o["x"] + o["w"] > 1920
                or o["y"] + o["h"] > 1080
            ):
                flag("Text box outside canvas", j)
        if s.get("notes", "").strip() and not any(
            o.get("narration")
            and not o["hidden"]
            and allowed(s, o)
            and audible(o, data["assets"].get(o["asset"], {}))
            and o["gain"] > 0
            for o in s["layers"]
        ):
            flag("Script without audible generated narration • check recorded voice")
        visible = sorted(
            (o["start"], o["start"] + o["length"])
            for o in s["layers"]
            if o.get("caption") and not o["hidden"]
        )
        if any(a[1] > b[0] for a, b in zip(visible, visible[1:])):
            flag("Overlapping captions")
        if not sounds:
            flag("No audible media")
        elif not captions:
            flag("No caption layers", kind="Info")
        if deep and sounds and not broken:
            try:
                peak, quiet = audio_report(data, root, s)
                if peak >= 1:
                    flag("Audio reaches clipping level")
                if quiet >= 3:
                    flag(f"{quiet:.1f} seconds of near silence")
            except (OSError, ValueError) as e:
                flag(str(e), kind="Error")
    return issues


def speech_review(data, root):
    """Compare the audible generated clip with its source script via Whisper."""
    from .ai import transcribe
    from .persistence import check_assets
    from difflib import SequenceMatcher
    import re

    root = Path(root)
    check_assets(root, data)
    issues = inspect(data, root, True)

    def words(text):
        return re.findall(r"\w+", re.sub(r"\[(?:pause [\d.]+|think|ask)\]", "", text.casefold()))

    for i, s in enumerate(data["slides"]):
        print(f"Checking speech • slide {i + 1} of {len(data['slides'])}", flush=True)
        for j, o in enumerate(s["layers"]):
            if not o.get("narration") or not o["asset"] or o["hidden"] or o["mute"]:
                continue
            n = min(o["length"], s["frames"] - o["start"])
            if n <= 0:
                continue
            path = root / data["assets"][o["asset"]]["path"]
            pieces = transcribe(str(path), o["offset"], n)
            heard = " ".join(x[2] for x in pieces)
            score = SequenceMatcher(
                None, words(s.get("notes", "")), words(heard), autojunk=False
            ).ratio()
            if o.get("voice", "a")[:1] in ("a", "b"):
                from .speech import academic

                expected = re.sub(r"\[(?:pause [\d.]+|think|ask)\]", "", s.get("notes", ""))
                score = SequenceMatcher(
                    None,
                    words(academic(expected)),
                    words(academic(heard)),
                    autojunk=False,
                ).ratio()
                if re.search(r"\d", expected) and words(academic(expected)) != words(
                    academic(heard)
                ):
                    issues.append(
                        (
                            i,
                            j,
                            "Review",
                            f"Check quantities • Whisper heard {heard[:180]}",
                        )
                    )
            if score < 0.65:
                issues.append(
                    (
                        i,
                        j,
                        "Review",
                        f"Whisper script match {score:.0%} • check names, numbers and omissions",
                    )
                )
    return issues
