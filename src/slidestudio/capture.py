from pathlib import Path
import os, subprocess, time, shutil, tempfile, sys, json
from . import wayland, x11
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QComboBox,
    QLabel,
    QPushButton,
    QMessageBox,
)
from PySide6.QtCore import QTimer


def devices(size):
    options = {"Screen": {}, "Camera": {}, "Audio": {}, "System": {}}

    def query(args):
        return subprocess.run(args, capture_output=True, text=True, timeout=4).stdout

    formats = query(["ffmpeg", "-hide_banner", "-devices"])
    if (
        "x11grab" in formats
        and x11.native()
    ):
        options["Screen"]["Primary X11 display"] = [
            "-f",
            "x11grab",
            "-framerate",
            "30",
            "-video_size",
            size,
            "-i",
            os.environ["DISPLAY"],
        ]
    if is_wayland() and not wayland.missing() and os.getenv("DBUS_SESSION_BUS_ADDRESS"):
        options["Screen"]["Wayland • choose in system dialog"] = "portal"
    if "video4linux2" in formats:
        for dev in Path("/dev").glob("video*"):
            if os.access(dev, os.R_OK):
                options["Camera"][str(dev)] = ["-f", "v4l2", "-i", str(dev)]
    if "pulse" in formats and shutil.which("pactl"):
        for line in query(["pactl", "list", "short", "sources"]).splitlines():
            name = line.split()[1]
            options["System" if name.endswith(".monitor") else "Audio"][name] = [
                "-f",
                "pulse",
                "-i",
                name,
            ]
    return options


def is_wayland():
    return bool(
        os.getenv("WAYLAND_DISPLAY") or os.getenv("XDG_SESSION_TYPE") == "wayland"
    )


class Session:
    def __init__(self, root):
        self.folder = Path(tempfile.mkdtemp(dir=root, prefix="take-"))
        self.jobs = []
        self.epoch = time.monotonic()

    def portal(self):
        with (self.folder / "Screen.log").open("w") as log:
            p = subprocess.Popen(
                [sys.executable, "-m", "slidestudio.wayland", str(self.folder)],
                stderr=log,
                stdin=subprocess.DEVNULL,
            )
        self.jobs.append(("Screen", p, self.folder / "Screen.mkv", 0))

    def begin(self):
        self.epoch = time.monotonic()
        (self.folder / "go").touch()

    def start(self, kind, args):
        path = self.folder / (kind + ".mkv")
        codec = (
            ["-c:a", "pcm_s16le"]
            if kind in ("Audio", "System")
            else ["-c:v", "libx264", "-preset", "ultrafast", "-threads", "3"]
        )
        if kind == "Audio":
            codec += [
                "-af",
                "asetnsamples=n=2400:p=0,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.Peak_level:file=levels.txt:direct=1",
            ]
        if kind == "Camera":
            codec += ["-pix_fmt", "yuv420p"]
        preview = (
            [
                "-map",
                "0:v",
                "-vf",
                "fps=5,scale=320:-2",
                "-threads",
                "1",
                "-f",
                "image2",
                "-update",
                "1",
                "-atomic_writing",
                "1",
                "preview.jpg",
            ]
            if kind == "Camera"
            else []
        )
        with path.with_suffix(".log").open("w") as log:
            now = time.monotonic()
            # Exclude setup latency before the first capture process.
            if not self.jobs:
                self.epoch = now
            start = round((now - self.epoch) * 30)
            p = subprocess.Popen(
                [
                    "ffmpeg",
                    "-nostats",
                    "-loglevel",
                    "warning",
                    "-n",
                    *args,
                    *codec,
                    path.name,
                    *preview,
                ],
                cwd=self.folder,
                stdin=subprocess.PIPE,
                stderr=log,
            )
            self.jobs.append((kind, p, path, start))

    def stop(self):
        (self.folder / "stop").touch()
        for _, p, _, _ in self.jobs:
            if p.poll() is None and p.stdin:
                try:
                    p.stdin.write(b"q\n")
                    p.stdin.flush()
                except OSError:
                    pass

    def done(self):
        return all(p.poll() is not None for _, p, _, _ in self.jobs)


from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QVBoxLayout,
    QTextEdit,
    QProgressBar,
    QSpinBox,
    QCheckBox,
)
from PySide6.QtGui import QPixmap
from .domain import uid
from . import media, persistence as db


def meter(folder):
    try:
        with (folder / "levels.txt").open("rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - 1024))
            for line in reversed(f.read().splitlines()):
                if b"Peak_level=" in line:
                    return max(0, min(60, round(60 + float(line.split(b"=")[-1]))))
    except (OSError, ValueError, OverflowError):
        pass
    return 0


def insert_segments(w, segments, base, corner, inks=None, replace=False):
    staged = {"assets": {}}
    clips = []
    cursor = base
    spread = 0
    for segment_no, segment in enumerate(segments):
        group = uid()
        end = cursor
        ends = []
        for kind, path, offset in segment:
            meta = media.probe(path)
            key = db.ingest(w.root, path, staged, meta)
            o = media.clip(meta, key, kind + " • " + path.parent.name, cursor + offset)
            o.update(recording=kind, group=group if len(segment) > 1 else "")
            if kind == "Camera":
                o.update(w=420, h=round(o["h"] * 420 / o["w"]))
                o.update(
                    x=1450 if "right" in corner else 50,
                    y=1030 - o["h"] if "Bottom" in corner else 50,
                )
            clips.append(o)
            ends.append(o["start"] + o["length"])
            end = max(end, ends[-1])
        if ends:
            spread = max(spread, max(ends) - min(ends))
        if inks:
            for stroke in inks[segment_no]:
                duration = (
                    min(end - cursor, stroke.get("until", end - cursor))
                    - stroke["start"]
                )
                if duration > 0:
                    clips.append(
                        dict(
                            stroke,
                            recording="Annotation",
                            group=group,
                            start=cursor + stroke["start"],
                            length=duration,
                        )
                    )
        cursor = end
    if not clips:
        return
    w.before()
    w.data["assets"].update(staged["assets"])
    if replace:
        w.layers[:] = [o for o in w.layers if not o.get("recording")]
    w.layers.extend(clips)
    w.s["frames"] = max(w.s["frames"], cursor)
    for o in w.layers:
        if o.get("deck"):
            o["length"] = w.s["frames"]
    w.index = len(w.layers) - 1
    w.redraw()
    w.backup()
    if spread > 6:
        w.statusBar().showMessage(
            f"Recording tracks end up to {spread} frames apart. Check sync before export. Originals kept.",
            20000,
        )


class Recorder(QDialog):
    def __init__(self, w, options):
        super().__init__(w)
        self.w = w
        self.options = options
        self.segments = []
        self.ink = []
        self.inks = []
        self.session = None
        self.state = "idle"
        self.elapsed = 0
        self.base = w.t
        self.setWindowTitle("SlideStudio • Recording studio")
        self.resize(850, 530)
        outer = QVBoxLayout(self)
        self.status = QLabel("Select inputs to start • No device is active")
        self.status.setStyleSheet(
            "font-size:17px;font-weight:bold;padding:10px;color:#a72b43"
        )
        outer.addWidget(self.status)
        columns = QHBoxLayout()
        outer.addLayout(columns, 1)
        form = QFormLayout()
        columns.addLayout(form)
        self.boxes = {}
        for k, choices in options.items():
            box = QComboBox()
            box.addItems(["Off", *choices])
            box.setEnabled(bool(choices))
            box.setMaximumWidth(300)
            form.addRow(dict(Audio="Microphone", System="System audio").get(k, k), box)
            self.boxes[k] = box
        self.corner = QComboBox()
        self.corner.addItems(["Bottom right", "Bottom left", "Top right", "Top left"])
        form.addRow("Camera position", self.corner)
        self.delay = QSpinBox()
        self.delay.setRange(0, 15)
        self.delay.setValue(3)
        self.delay.setSuffix(" seconds")
        form.addRow("Countdown", self.delay)
        self.level = QProgressBar()
        self.level.setRange(0, 60)
        self.level.setValue(0)
        self.level.setFormat("Peak   −60 to 0 dB")
        form.addRow("Microphone", self.level)
        self.camera = QLabel("Camera preview during recording")
        self.camera.setAlignment(Qt.AlignCenter)
        self.camera.setFixedSize(320, 180)
        self.camera.setStyleSheet("background:#132643;color:#cbd8f6;border-radius:8px")
        form.addRow(self.camera)
        self.mirror_camera = QCheckBox("Show camera on audience display")
        form.addRow(self.mirror_camera)
        right = QVBoxLayout()
        columns.addLayout(right, 1)
        right.addWidget(QLabel("TELEPROMPTER   /   " + w.s["title"][:38]))
        self.prompt = QTextEdit()
        self.prompt.setPlainText(w.s.get("notes", ""))
        self.prompt.setPlaceholderText("No script. Enter temporary cue notes here.")
        self.prompt.setStyleSheet("font-size:21px;padding:10px")
        right.addWidget(self.prompt, 1)
        from .ink import Pad

        self.pad = Pad(self)
        right.addWidget(self.pad)
        right.addWidget(
            QPushButton("Show or hide audience display", clicked=lambda: audience(self))
        )
        tools = QHBoxLayout()
        for label in ("Pen", "Highlighter", "Laser", "Clear"):
            b = QPushButton(label)
            b.clicked.connect(
                lambda _, name=label: (
                    self.pad.clear()
                    if name == "Clear"
                    else setattr(self.pad, "tool", name)
                )
            )
            tools.addWidget(b)
        right.addLayout(tools)
        self.speed = QSpinBox()
        self.speed.setRange(0, 180)
        self.speed.setValue(120)
        self.speed.setSuffix(" words/min • 0 for manual")
        right.addWidget(self.speed)
        self.notice = QLabel(
            "Screen recording includes visible controls. Move this panel to another monitor or select a window. Pause saves a segment."
        )
        self.notice.setWordWrap(True)
        if is_wayland() and not options["Screen"]:
            self.notice.setText(
                "Wayland unavailable. Check D-Bus, the ScreenCast portal and GStreamer. Use Import for external recordings."
            )
        outer.addWidget(self.notice)
        self.retake = QCheckBox(
            "Replace previous recording tracks on this slide after a successful take"
        )
        self.retake.setVisible(any(o.get("recording") for o in w.layers))
        self.retake.setEnabled(
            not any(o.get("recording") and o["locked"] for o in w.layers)
        )
        outer.addWidget(self.retake)
        row = QHBoxLayout()
        outer.addLayout(row)
        for key, label, fn in [
            ("start", "Start recording", self.start),
            ("pause", "Pause", self.pause),
            ("stop", "Finish and insert", self.finish),
            ("cancel", "Cancel", self.reject),
        ]:
            b = QPushButton(label)
            setattr(self, key + "Button", b)
            b.clicked.connect(fn)
            row.addWidget(b)
        self.startButton.setObjectName("primary")
        self.stopButton.setEnabled(False)
        self.pauseButton.setEnabled(False)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(100)
        self.error = ""

    def start(self):
        if self.state not in ("idle", "paused"):
            return
        self.choices = {
            k: self.options[k][b.currentText()]
            for k, b in self.boxes.items()
            if b.currentIndex()
        }
        if not self.choices:
            self.status.setText("Choose at least one source.")
            return
        if shutil.disk_usage(self.w.root).free < 512 * 1024**2:
            self.status.setText("At least 512 MiB free space required.")
            return
        for b in self.boxes.values():
            b.setEnabled(False)
        self.startButton.setEnabled(False)
        self.stopButton.setEnabled(False)
        self.pauseButton.setEnabled(False)
        try:
            self.session = Session(self.w.root / "recordings")
            if self.choices.get("Screen") == "portal":
                self.state = "consent"
                self.status.setText("Waiting for desktop permission…")
                self.session.portal()
            else:
                self.countdown()
        except Exception as e:
            self.end("failed", str(e))

    def countdown(self):
        self.state = "countdown"
        self.deadline = time.monotonic() + self.delay.value()

    def begin(self):
        self.ink = []
        self.pad.active = None
        self.session.begin()
        for k, args in self.choices.items():
            if args != "portal":
                self.session.start(k, args)
        self.state = "recording"
        self.status.setText("● RECORDING")
        self.stopButton.setEnabled(True)
        self.pauseButton.setEnabled(True)

    def pause(self):
        if self.state == "recording":
            self.end("pause")
        elif self.state == "paused":
            self.start()

    def finish(self):
        if self.state == "recording":
            self.end("finish")
        elif self.state == "paused":
            self.accept()

    def reject(self):
        if self.state == "finalizing":
            return
        if self.session:
            self.end("cancel")
        else:
            super().reject()

    def end(self, action, error=""):
        if self.state == "recording":
            self.elapsed += time.monotonic() - self.session.epoch
        self.action = action
        self.error = error
        self.state = "finalizing"
        self.status.setText("Finalizing media…")
        self.pauseButton.setEnabled(False)
        self.stopButton.setEnabled(False)
        self.deadline = time.monotonic() + 15
        if self.session:
            self.session.stop()

    def poll(self):
        try:
            self.update_state()
        except Exception as e:
            if self.state == "finalizing":
                self.error = str(e)
                super().reject()
            else:
                self.end("failed", str(e))

    def update_state(self):
        s = self.session
        if self.state in ("idle", "paused"):
            return
        if self.state == "finalizing":
            if s and not s.done():
                if time.monotonic() > self.deadline:
                    for _, p, _, _ in s.jobs:
                        if p.poll() is None:
                            p.kill()
                    self.error = "Finalization timed out."
                    self.action = "failed"
                return
            self.session = None
            if self.action in ("cancel", "failed"):
                return super().reject()
            files = []
            for k, p, path, offset in s.jobs:
                if p.returncode or not path.exists() or not path.stat().st_size:
                    self.error = f"{k} failed. Inspect {path.with_suffix('.log')}"
                    return super().reject()
                files.append((k, path, offset))
            self.segments.append(files)
            self.inks.append(self.ink)
            self.ink = []
            self.pad.update()
            if self.action == "finish":
                return self.accept()
            self.state = "paused"
            self.pauseButton.setText("Resume")
            self.pauseButton.setEnabled(True)
            self.stopButton.setEnabled(True)
            self.status.setText(
                f"Paused • {self.elapsed:.1f} s • Resume creates a new segment"
            )
            return
        for k, p, path, _ in s.jobs:
            if p.poll() is not None:
                log = path.with_suffix(".log")
                detail = log.read_text(errors="replace")[-350:] if log.exists() else ""
                return self.end("failed", f"{k} stopped. {detail} See {log}")
        if self.state == "consent":
            if (s.folder / "ready").is_file():
                self.countdown()
        elif self.state == "countdown":
            remaining = self.deadline - time.monotonic()
            self.status.setText(f"Starting in {max(0, int(remaining) + 1)}…")
            if remaining <= 0:
                self.pauseButton.setText("Pause")
                self.begin()
        elif self.state == "recording":
            if shutil.disk_usage(self.w.root).free < 100 * 1024**2:
                return self.end("finish")
            elapsed = self.elapsed + time.monotonic() - s.epoch
            self.status.setText(
                f"● RECORDING     {int(elapsed) // 60:02d}:{elapsed % 60:04.1f}    •    Take {len(self.segments) + 1}"
            )
            self.level.setValue(meter(s.folder))
            self.pad.update()
            image = s.folder / "preview.jpg"
            if image.exists():
                preview = QPixmap()
                if preview.loadFromData(image.read_bytes()):
                    self.camera.setPixmap(
                        preview.scaled(self.camera.size(), Qt.KeepAspectRatio)
                    )
            if self.speed.value():
                bar = self.prompt.verticalScrollBar()
                bar.setValue(
                    int(
                        bar.maximum()
                        * elapsed
                        * self.speed.value()
                        / 60
                        / max(1, len(self.prompt.toPlainText().split()))
                    )
                )

    def done(self, result):
        if getattr(self, "audience", None):
            self.audience.close()
        self.timer.stop()
        self.state = "finished" if result else "cancelled"
        super().done(result)


def record(w):
    w.stop()
    if not w.saved and not w.save():
        return
    try:
        opts = x11.sources(w)
        panel = Recorder(w, opts)
        if panel.exec():
            insert_segments(
                w,
                panel.segments,
                panel.base,
                panel.corner.currentText(),
                panel.inks,
                panel.retake.isChecked(),
            )
        elif panel.error:
            w.error(panel.error + "\nTakes remain in " + str(w.root / "recordings"))
        else:
            w.statusBar().showMessage(
                "Cancelled. Any captured files remain in recordings/."
            )
    except Exception as e:
        w.error(e)


def check_wayland(w):
    """Record a short, explicitly authorized temporary desktop sample and decode it."""
    from PySide6.QtWidgets import QProgressDialog

    if not is_wayland():
        return w.error("Switch to a Wayland desktop to run this test.")
    missing = wayland.missing()
    if missing:
        return w.error("Install missing GStreamer components: " + ", ".join(missing))
    if (
        QMessageBox.question(
            w,
            "Wayland test",
            "Choose a non-sensitive test window in the system picker. Record five seconds without audio, verify the video, then delete this temporary file?",
        )
        != QMessageBox.Yes
    ):
        return
    w.stop()
    with tempfile.TemporaryDirectory() as tmp:
        take = Session(Path(tmp))
        dlg = QProgressDialog("Waiting for desktop consent…", "Cancel", 0, 50, w)
        dlg.setWindowTitle("Wayland capture test")
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        timer = QTimer(dlg)

        def tick():
            if take.done():
                dlg.accept()
                return
            if not (take.folder / "ready").exists():
                return
            if not (take.folder / "go").exists():
                take.begin()
                dlg.setLabelText("Recording a temporary test clip…")
            elapsed = time.monotonic() - take.epoch
            dlg.setValue(min(50, int(elapsed * 10)))
            if elapsed >= 5:
                take.stop()
                dlg.setLabelText("Validating the recording…")

        try:
            take.portal()
            timer.timeout.connect(tick)
            timer.start(100)
            result = dlg.exec()
            timer.stop()
            take.stop()
            _, process, path, _ = take.jobs[0]
            try:
                process.wait(timeout=16)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise RuntimeError("Portal did not shut down within 16 seconds.")
            if not result:
                return
            if process.returncode:
                raise RuntimeError(
                    path.with_suffix(".log").read_text(errors="replace")[-500:]
                )
            info = media.probe(path)
            if info["frames"] < 60 or media.Decoder()(path, 15).isNull():
                raise ValueError("No usable video returned by the desktop.")
            QMessageBox.information(
                w,
                "Wayland capture passed",
                f"{info['width']} × {info['height']} • {info['frames'] / 30:.2f} seconds of decodable video.",
            )
        except Exception as e:
            w.error(e)


def audience(panel):
    """Mirror only the presentation surface. Notes and controls stay private."""
    from PySide6.QtWidgets import QApplication, QInputDialog
    from .ink import Pad

    if getattr(panel, "audience", None) and panel.audience.isVisible():
        panel.audience.close()
        return
    screens = QApplication.screens()
    names = [
        f"{n + 1}   {s.name()}   {s.size().width()}×{s.size().height()}"
        for n, s in enumerate(screens)
    ]
    name, ok = QInputDialog.getItem(
        panel,
        "Audience display",
        "Choose a screen",
        names,
        next((i for i, s in enumerate(screens) if s != panel.screen()), 0),
        False,
    )
    if not ok:
        return
    screen = screens[names.index(name)]
    if getattr(panel, "audience", None):
        panel.audience.deleteLater()
    view = panel.audience = Pad(panel)
    view.for_audience = True
    view.setWindowFlag(Qt.Window, True)
    view.setWindowTitle("SlideStudio • Audience")
    view.setAttribute(Qt.WA_TransparentForMouseEvents)
    view.setGeometry(screen.availableGeometry())
    view.winId()
    view.windowHandle().setScreen(screen)
    if len(screens) > 1 and screen != panel.screen():
        view.showFullScreen()
    else:
        view.resize(720, 405)
        view.show()
    panel.timer.timeout.connect(view.update)
