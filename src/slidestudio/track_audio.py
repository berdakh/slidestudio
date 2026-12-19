"""Local audio exchange for the timeline. All times are integer project frames."""

import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QFileDialog, QLabel, QProgressDialog

from .platform_support import media_tool
from . import media
from . import persistence as db
from .editing import allowed
from .export import mix
from .recording_folders import ensure_project

FORMATS = {
    ".mp3": ("MP3", ["-c:a", "libmp3lame", "-b:a", "192k"]),
    ".wav": ("WAV", ["-c:a", "pcm_s16le"]),
    ".flac": ("FLAC", ["-c:a", "flac"]),
    ".m4a": ("M4A", ["-c:a", "aac", "-b:a", "192k"]),
}
FILTERS = {f"{name} (*{ext})": ext for ext, (name, _) in FORMATS.items()}


def work(w, label, fn):
    # Keep the project modal while probing/copying or encoding off the UI thread.
    dialog = QProgressDialog(label, "", 0, 0, w)
    dialog.setCancelButton(None)
    dialog.setWindowFlag(Qt.WindowCloseButtonHint, False)
    dialog.setMinimumDuration(0)
    timer = QTimer(dialog)
    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(fn)
        timer.timeout.connect(lambda: dialog.accept() if job.done() else None)
        timer.start(60)
        while not job.done():
            dialog.exec()
        timer.stop()
        dialog.hide()
        dialog.deleteLater()
        return job.result()


def stage(root, files, start):
    staged = {"assets": {}}
    clips = []
    try:
        for path in files:
            meta = media.probe(path)
            if not meta["audio"] or start + meta["frames"] > 10800000:
                raise ValueError(f"Missing audio or invalid duration in {path.name}")
            # An MP3 can include cover art that ffprobe reports as a video stream.
            meta.update(width=0, height=0)
            key = db.ingest(root, path, staged, meta)
            clips.append(media.clip(meta, key, path.name, start))
    except Exception:
        for info in staged["assets"].values():
            (root / info["path"]).unlink(missing_ok=True)
        raise
    return staged["assets"], clips


def import_tracks(w, below=None):
    w.stop()
    names, _ = QFileDialog.getOpenFileNames(
        w,
        "Import audio at playhead",
        "",
        "Audio (*.mp3 *.wav *.flac *.m4a *.aac *.ogg *.opus *.aiff *.aif *.wma *.webm);;All files (*)",
    )
    if names:
        insert_files(w, [Path(name) for name in names], w.t, below)


def insert_files(w, files, start, below=None):
    w.stop()
    first = w.lanes.scroll.value()
    try:
        if not ensure_project(w):
            return
        root = w.root
        assets, clips = work(w, "Importing audio…", lambda: stage(root, files, start))
    except (
        OSError,
        ValueError,
        KeyError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as exc:
        return w.error(f"Could not import audio. {exc}")
    at = len(w.layers) if below is None else below + 1
    w.before()
    w.data["assets"].update(assets)
    w.layers[at:at] = clips
    w.s["frames"] = max(w.s["frames"], start + max(o["length"] for o in clips))
    w.index = at
    w.redraw()
    w.lanes.scroll.setValue(first)
    w.seek(start)
    w.tracks.scrollToItem(w.tracks.item(at))
    w.backup()
    w.statusBar().showMessage(
        f"Added {len(clips)} audio track(s) at {start / 30:.2f} s", 6000
    )


def encode(root, assets, clips, target):
    ext = target.suffix.lower()
    if ext not in FORMATS:
        raise ValueError("Choose MP3, WAV, FLAC or M4A.")
    if target.exists() or target.is_symlink():
        raise FileExistsError("Choose a new filename to protect existing recordings.")
    if not clips or any(
        o["kind"] != "Audio" or not assets[o["asset"]]["audio"] for o in clips
    ):
        raise ValueError("Select an audio track first.")
    first = min(o["start"] for o in clips)
    layers = [dict(o, start=o["start"] - first) for o in clips]
    if len(layers) == 1:
        # Explicitly exporting a take isolates it even if muted in the mix.
        layers[0].update(mute=False, hidden=False)
    elif not any(
        media.audible(o, assets[o["asset"]]) and allowed({"layers": layers}, o)
        for o in layers
    ):
        raise ValueError("Unmute a Voice take before exporting the mix.")
    total = max(o["start"] + o["length"] for o in layers)
    data = {"slides": [{"layers": layers, "frames": total}], "assets": assets}
    # Reserve input zero as in the video exporter and share its exact mix graph.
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
    filters = mix(data, root, args, total)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        path = Path(folder) / ("audio" + ext)
        result = subprocess.run(
            args
            + [
                "-filter_complex",
                ";".join(filters),
                "-map",
                "[m]",
                "-ar",
                "48000",
                "-ac",
                "2",
                *FORMATS[ext][1],
                str(path),
            ],
            check=False,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
        )
        if result.returncode or not path.stat().st_size:
            raise RuntimeError(result.stderr[-600:] or "Empty audio output")
        # Publish only complete files and never replace a source or previous export.
        try:
            os.link(path, target)
        except FileExistsError:
            raise
        except OSError:
            # Removable drives may lack hard-link support.
            with path.open("rb") as src, target.open("xb") as dst:
                try:
                    shutil.copyfileobj(src, dst)
                    dst.flush()
                except OSError:
                    target.unlink(missing_ok=True)
                    raise


def export_tracks(w, indices):
    w.stop()
    clips = [w.layers[i] for i in indices]
    if not clips:
        return
    title = "Voice mix" if len(clips) > 1 else "Voice track"
    name, choice = QFileDialog.getSaveFileName(
        w,
        "Export " + title,
        str(Path.home() / title),
        ";;".join(FILTERS),
        options=QFileDialog.DontConfirmOverwrite,
    )
    if not name:
        return
    path = Path(name)
    if not path.suffix:
        path = path.with_suffix(FILTERS.get(choice, ".mp3"))
    root, assets = w.root, w.data["assets"]
    try:
        work(w, "Exporting audio…", lambda: encode(root, assets, clips, path))
    except (
        OSError,
        ValueError,
        KeyError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as exc:
        return w.error(f"Could not export audio. {exc}")
    w.statusBar().showMessage(f"Audio exported to {path}", 10000)


class AudioDrop(QObject):
    """Copy local recordings onto new rows at the indicated timeline frame."""

    extensions = (
        ".mp3",
        ".wav",
        ".flac",
        ".m4a",
        ".aac",
        ".ogg",
        ".opus",
        ".aiff",
        ".aif",
        ".wma",
    )

    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.view = w.tracks.viewport()
        ruler = w.lanes.ruler
        self.line = QLabel(self.view)
        self.label = QLabel(ruler)
        for widget in (self.line, self.label):
            widget.setAttribute(Qt.WA_TransparentForMouseEvents)
            widget.hide()
        self.line.setStyleSheet("background: #62e4c3; border: 1px solid #122b2b;")
        self.label.setStyleSheet(
            "background: #62e4c3; color: #10221e; font-weight: bold;"
        )
        for area in (self.view, ruler):
            area.setAcceptDrops(True)
            area.installEventFilter(self)
        w.tracks.setToolTip(
            w.tracks.toolTip()
            + " Drop MP3 or WAV files here to add audio at the pointer."
        )

    def clear(self):
        self.line.hide()
        self.label.hide()

    def eventFilter(self, area, event):
        kind = event.type()
        if kind == QEvent.DragLeave:
            self.clear()
            return False
        if kind not in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop):
            return False
        urls = event.mimeData().urls()
        if (
            not urls
            or not event.possibleActions() & Qt.CopyAction
            or any(
                not u.isLocalFile()
                or Path(u.toLocalFile()).suffix.lower() not in self.extensions
                for u in urls
            )
        ):
            self.clear()
            event.ignore()
            return True

        w = self.w
        lanes = w.lanes
        left, scale, first = lanes.mapping()
        frame = max(first, min(first + lanes.span(), lanes.frame(event.position().x())))
        event.setDropAction(Qt.CopyAction)
        event.accept()
        if kind != QEvent.Drop:
            x = round(left + (frame - first) * scale)
            self.line.setGeometry(x - 2, 0, 5, self.view.height())
            self.label.setText(f"  + Audio   {frame / 30:.2f} s   ·   {frame} f  ")
            self.label.adjustSize()
            self.label.move(
                min(x + 4, max(0, lanes.ruler.width() - self.label.width())), 0
            )
            for widget in (self.line, self.label):
                widget.show()
                widget.raise_()
            return True

        self.clear()
        files = [Path(u.toLocalFile()) for u in urls]
        row = (
            w.tracks.indexAt(event.position().toPoint()).row()
            if area is self.view
            else -1
        )
        if row in w.voice_ranges.rows:
            row = max(w.voice_ranges.rows)
        slide = w.s
        w.stop()

        # Finish the native file manager drop before showing any modal progress UI.
        def accept_files():
            if w.s is slide:
                insert_files(w, files, frame, row if row >= 0 else None)

        QTimer.singleShot(0, w, accept_files)
        return True
