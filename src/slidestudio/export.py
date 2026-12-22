import subprocess, tempfile, os
import signal
from contextlib import contextmanager
from threading import Condition
from pathlib import Path
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QPainter, QImage
from .platform_support import LINUX, media_tool
from .media import Decoder, probe, audible
from .render import paint
from .publishing import metadata
from . import acceleration as accel
from math import gcd
from .editing import mix_fades, allowed
from .persistence import check_assets


class ExportControl:
    """Pause the render thread at checkpoints and suspend its active encoder."""

    def __init__(self):
        self.condition = Condition()
        self.process = None
        self.paused = False
        self.cancelled = False

    def __call__(self):
        with self.condition:
            self.condition.wait_for(lambda: not self.paused or self.cancelled)
            return self.cancelled

    def set_paused(self, paused):
        with self.condition:
            if self.cancelled or not LINUX:
                return False
            if self.paused != paused:
                self.paused = paused
                if self.process is not None:
                    self.process.send_signal(signal.SIGSTOP if paused else signal.SIGCONT)
                self.condition.notify_all()
            return True

    def cancel(self):
        with self.condition:
            if self.paused and self.process is not None:
                self.process.send_signal(signal.SIGCONT)
            self.cancelled = True
            self.paused = False
            self.condition.notify_all()

    @contextmanager
    def watch(self, process):
        with self.condition:
            self.process = process
            if self.paused:
                process.send_signal(signal.SIGSTOP)
        try:
            yield process
        finally:
            with self.condition:
                self.process = None


@contextmanager
def encoder_process(args, control, **kwargs):
    with subprocess.Popen(args, **kwargs) as process:
        if isinstance(control, ExportControl):
            with control.watch(process):
                yield process
        else:
            yield process


def still(s):
    return not s.get("dip") and not any(
        o["kind"] != "Audio"
        and not o["hidden"]
        and (
            o["kind"] in ("Video", "Ink")
            or o["start"]
            or o["length"] < s["frames"]
            or any(
                o.get(k)
                for k in ("wipe", "motion", "keys", "reveals", "fade_in", "fade_out")
            )
        )
        for o in s["layers"]
    )


def step(data):
    slides = data["slides"]
    if all(map(still, slides)):
        return gcd(30, *(s["frames"] for s in slides))
    # Whole-second builds can reuse pixels until the next cue.
    for s in slides:
        if s["frames"] % 30 or s.get("dip"):
            return 1
        for o in s["layers"]:
            if o["hidden"] or o["kind"] == "Audio":
                continue
            if o["kind"] in ("Video", "Ink") or any(
                o.get(k) for k in ("wipe", "motion", "keys", "fade_in", "fade_out")
            ):
                return 1
            if (
                o["start"] % 30
                or o["length"] % 30
                or any((t - o["offset"]) % 30 for t in o.get("reveals", []))
            ):
                return 1
    return 30


class EncodeFailure(RuntimeError):
    pass


def export(
    data,
    root,
    out,
    height=1080,
    progress=lambda n: None,
    cancel=lambda: False,
    mode="auto",
    status=lambda msg: None,
):
    if cancel():
        raise RuntimeError("Cancelled")
    key, node = accel.choose(mode, height)
    status(accel.NAMES[key])
    try:
        _encode(data, root, out, height, progress, cancel, status, key, node)
    except EncodeFailure:
        if key == "cpu" or mode != "auto" or cancel():
            raise
        status("GPU failed • retrying on CPU")
        progress(0)
        _encode(data, root, out, height, progress, cancel, status, "cpu", "")


def _encode(data, root, out, height, progress, cancel, status, key, node):
    if out.exists():
        raise FileExistsError("Select a new filename")
    check_assets(root, data)
    width = height * 16 // 9
    total = sum(s["frames"] for s in data["slides"])
    stride = step(data)
    before, after = accel.encoding(key, node, stride)
    args = [
        media_tool("ffmpeg"),
        "-v",
        "error",
        "-nostdin",
        *before,
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgba",
        "-s",
        f"{width}x{height}",
        "-r",
        f"30/{stride}",
        "-i",
        "pipe:0",
    ]
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        if (
            sum(
                bool(o["asset"] and data["assets"][o["asset"]].get("audio"))
                for s in data["slides"]
                for o in s["layers"]
            )
            > 12
            and len(data["slides"]) > 1
        ):
            audio = Path(temp) / "mix.pcm"
            premix(data, root, audio, cancel, status)
            status(accel.NAMES[key])
            args += ["-f", "s16le", "-ar", "48000", "-ac", "2", "-i", str(audio)]
            filters = ["[1:a]anull[m]"]
        else:
            filters = mix(data, root, args, total)
        tmp = Path(temp) / "result.mp4"
        meta_path = Path(temp) / "chapters.txt"
        meta_path.write_text(metadata(data), encoding="utf8")
        index = args.count("-i")
        args += [
            "-f",
            "ffmetadata",
            "-i",
            str(meta_path),
            "-map_chapters",
            str(index),
            "-filter_complex",
            ";".join(filters),
            "-map",
            "0:v",
            "-map",
            "[m]",
            *after,
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(tmp),
        ]
        decoder = Decoder()
        decoder.strict = True
        frame = QImage(width, height, QImage.Format_RGBA8888)
        count = 0
        with (
            tempfile.TemporaryFile() as log,
            encoder_process(args, cancel, stdin=subprocess.PIPE, stderr=log) as p,
        ):
            try:
                for s in data["slides"]:
                    dynamic = not still(s)
                    for t in range(0, s["frames"], stride):
                        if cancel():
                            raise RuntimeError("Cancelled")
                        if t == 0 or dynamic:
                            painter = QPainter(frame)
                            try:
                                painter.scale(height / 1080, height / 1080)
                                paint(painter, s, data, root, t, decoder=decoder)
                            finally:
                                painter.end()
                        p.stdin.write(frame.constBits())
                        count += stride
                        if count % 5 == 0:
                            progress(min(count, total - 1))
                if cancel():
                    raise RuntimeError("Cancelled")
                progress(total - 1)
                status("Finalizing MP4")
                p.stdin.close()
                while p.poll() is None:
                    if cancel():
                        raise RuntimeError("Cancelled")
                    try:
                        p.wait(timeout=0.2)
                    except subprocess.TimeoutExpired:
                        continue
                if p.returncode:
                    raise BrokenPipeError
            except BrokenPipeError:
                log.seek(0)
                if cancel():
                    raise RuntimeError("Cancelled")
                raise EncodeFailure(log.read().decode(errors="replace")[-1000:])
            finally:
                if p.poll() is None:
                    p.kill()
                    p.wait()
                decoder.clear()
        meta = probe(tmp)
        if (
            not meta["audio"]
            or abs(meta["frames"] - total) > 1
            or meta["height"] != height
            or meta["width"] != width
        ):
            raise EncodeFailure("Output validation failed")
        if cancel():
            raise RuntimeError("Cancelled")
        os.link(tmp, out)
        progress(total)


def separate(
    data,
    root,
    out,
    height=1080,
    progress=lambda n: None,
    cancel=lambda: False,
    mode="auto",
    status=lambda msg: None,
):
    if any(out.iterdir()):
        raise ValueError("Choose an empty output folder.")
    base = 0
    with tempfile.TemporaryDirectory(dir=out) as folder:
        paths = []
        for i, s in enumerate(data["slides"], 1):
            path = Path(folder) / f"Slide-{i:03d}.mp4"
            export(
                dict(data, slides=[s]),
                root,
                path,
                height,
                lambda n: progress(base + n),
                cancel,
                mode,
                status,
            )
            base += s["frames"]
            paths.append(path)
        if cancel():
            raise RuntimeError("Cancelled")
        for path in paths:
            os.link(path, out / path.name)


class Job(QThread):
    progress = Signal(int)
    status = Signal(str)

    def __init__(self, *args, mode="auto"):
        self.mode = mode
        super().__init__()
        self.args = args
        self.error = ""
        self.control = ExportControl()

    def set_paused(self, paused):
        return self.control.set_paused(paused)

    def requestInterruption(self):
        super().requestInterruption()
        self.control.cancel()

    def run(self):
        try:
            # Linux nice values are per thread. FFmpeg inherits the export
            # worker's priority, leaving playback and capture at normal priority.
            if QThread.currentThread() is self:
                try:
                    os.nice(5)
                except OSError:
                    pass
            fn = separate if self.args[2].is_dir() else export
            fn(
                *self.args,
                self.progress.emit,
                self.control,
                self.mode,
                self.status.emit,
            )
        except Exception as e:
            self.error = str(e)


def mix(data, root, args, total):
    filters = [f"anullsrc=r=48000:cl=stereo,atrim=end_sample={total * 1600}[a0]"]
    pos = 0
    for s in data["slides"]:
        for o in s["layers"]:
            if not o["asset"] or o["hidden"]:
                continue
            meta = data["assets"][o["asset"]]
            path = root / meta["path"]
            if not path.is_file():
                raise FileNotFoundError(path)
            n = min(o["length"], s["frames"] - o["start"])
            if not allowed(s, o) or not audible(o, meta) or n <= 0:
                continue
            args += ["-i", str(path)]
            i = len(filters)
            filters.append(
                f"[{i}:a:0]aresample=48000,atrim=start_sample={o['offset'] * 1600}:end_sample={(o['offset'] + n) * 1600},asetpts=PTS-STARTPTS,volume={o['gain'] / 100}{mix_fades(o)},adelay={(pos + o['start']) * 1600}S:all=1[a{i}]"
            )
        pos += s["frames"]
    filters.append(
        "".join(f"[a{i}]" for i in range(len(filters)))
        + f"amix=inputs={len(filters)}:duration=first:normalize=0[m]"
    )
    return filters


def premix(data, root, path, cancel, status=lambda msg: None):
    """Keep decoder count proportional to simultaneous layers, not lecture length."""
    with path.open("xb") as pcm:
        for index, slide in enumerate(data["slides"], 1):
            status(f"Mixing audio • slide {index} of {len(data['slides'])}")
            if cancel():
                raise RuntimeError("Cancelled")
            start = pcm.tell()
            args = [
                media_tool("ffmpeg"),
                "-nostdin",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=s=16x16:d=0.04",
            ]
            filters = mix(dict(data, slides=[slide]), root, args, slide["frames"])
            args += [
                "-filter_complex",
                ";".join(filters),
                "-map",
                "[m]",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-f",
                "s16le",
                "pipe:1",
            ]
            with (
                tempfile.TemporaryFile() as log,
                encoder_process(args, cancel, stdout=pcm, stderr=log) as proc,
            ):
                while proc.poll() is None:
                    if cancel():
                        proc.kill()
                        raise RuntimeError("Cancelled")
                    try:
                        proc.wait(timeout=0.1)
                    except subprocess.TimeoutExpired:
                        pass
                if proc.returncode:
                    log.seek(0)
                    raise RuntimeError(log.read().decode(errors="replace")[-800:])
            if pcm.tell() - start != slide["frames"] * 6400:
                raise ValueError("Audio sample count mismatch")
