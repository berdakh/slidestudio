from pathlib import Path
import os, subprocess, time, shutil, tempfile, sys, json
from .platform_support import media_tool
from . import wayland, x11
from .microphone import Processing
from .recording_folders import ensure_project
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QComboBox,
    QLabel,
    QPushButton,
    QMessageBox,
    QWidget,
)
from PySide6.QtCore import QTimer


def devices(size, voice_only=False):
    from .platform_support import LINUX

    options = {"Screen": {}, "Camera": {}, "Audio": {}, "System": {}}
    if not LINUX:
        return options

    def query(args):
        return subprocess.run(args, capture_output=True, text=True, timeout=4).stdout

    formats = query([media_tool("ffmpeg"), "-hide_banner", "-devices"])
    if not voice_only and "x11grab" in formats and x11.native():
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
    if (
        not voice_only
        and is_wayland()
        and not wayland.missing()
        and os.getenv("DBUS_SESSION_BUS_ADDRESS")
    ):
        options["Screen"]["Wayland • choose in system dialog"] = "portal"
    if not voice_only and "video4linux2" in formats:
        from .device_check import camera_name

        for dev in sorted(Path("/dev").glob("video[0-9]*")):
            name = camera_name(dev)
            if name:
                options["Camera"][f"{name} • {dev}"] = ["-f", "v4l2", "-i", str(dev)]
    if "pulse" in formats:
        from .device_check import pulse

        for line in pulse("list", "short", "sources").splitlines():
            if len(line.split()) < 2:
                continue
            name = line.split()[1]
            if voice_only and name.endswith(".monitor"):
                continue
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
        self.processing = Processing()
        self.reference = None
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
            args = self.processing.arguments(
                args,
                self.reference,
                "asetnsamples=n=2400:p=0,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.Peak_level:file=levels.txt:direct=1",
            )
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
                    media_tool("ffmpeg"),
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


def insert_segments(w, segments, base, corner, inks=None, replace=False, *, teaching=False):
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
    if teaching and cursor > w.s["frames"]:
        for o in w.layers:
            if (o["kind"] in ("Image", "Text", "Ink", "Rectangle", "Ellipse")
                and o["start"] == 0 and o["length"] == w.s["frames"]
                and not o.get("recording") and not o["locked"]):
                o["length"] = cursor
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
    def __init__(self, w, options, voice_only=False):
        super().__init__(w)
        self.w = w
        self.options = options
        self.voice_only = voice_only
        self.segments = []
        self.ink = []
        self.inks = []
        self.session = None
        self.state = "idle"
        self.elapsed = 0
        self.base = w.t
        self.prompt_window = None
        self.display_labels = []
        self.display_timer = QTimer(self)
        self.display_timer.setSingleShot(True)
        self.display_timer.timeout.connect(self.hide_display_labels)
        self.setWindowTitle("SlideStudio • Recording studio")
        self.resize(850, 530)
        if getattr(self, "teaching", False):
            self.settings_holder = QWidget(self)
            self.settings_holder.hide()
            outer = QVBoxLayout(self.settings_holder)
        else:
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
        from .device_check import labels, preferred, select

        self.boxes = {}
        for k, choices in options.items():
            box = QComboBox()
            saved = w.workspace.value("devices/" + k, "")
            box.addItem("Off")
            descriptions = labels(k, choices)
            for key in sorted(choices, key=lambda item: item != saved):
                box.addItem(descriptions.get(key, key), key)
            if voice_only and k == "Audio" and choices:
                select(box, preferred(k, choices, w.workspace))
            box.currentTextChanged.connect(box.setToolTip)
            box.setToolTip(box.currentText())
            box.setEnabled(bool(choices))
            box.setMaximumWidth(300)
            box.setMinimumWidth(215)
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            if not voice_only or k == "Audio":
                form.addRow(
                    dict(Audio="Microphone", System="System audio").get(k, k), box
                )
            self.boxes[k] = box
        if not voice_only:
            identify = QPushButton("Identify displays")
            identify.setAutoDefault(False)
            identify.setToolTip("Show the numbers used in Screen and Audience display")
            identify.clicked.connect(self.identify_displays)
            form.addRow(identify)
            tip = QLabel(
                "Screen records a display. System audio records sound played by your "
                "computer. For voice only, choose a microphone and leave the other inputs off."
            )
            tip.setWordWrap(True)
            tip.setMaximumWidth(320)
            form.addRow(tip)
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
        if voice_only:
            for widget in (self.mirror_camera, self.camera, self.corner):
                form.setRowVisible(widget, False)
        self.checkButton = QPushButton(
            "Test microphone and speakers…"
            if voice_only
            else "Test microphone, speakers and camera…"
        )
        self.checkButton.clicked.connect(self.check_devices)
        form.addRow(self.checkButton)
        self.processing_label = QLabel()
        self.processing_label.setWordWrap(True)
        form.addRow(self.processing_label)
        self.update_processing()
        right = QVBoxLayout()
        columns.addLayout(right, 1)
        self.prompt_dock = QWidget()
        self.prompt_dock_layout = QVBoxLayout(self.prompt_dock)
        self.prompt_dock_layout.setContentsMargins(0, 0, 0, 0)
        self.prompt_panel = QWidget()
        prompt_layout = QVBoxLayout(self.prompt_panel)
        prompt_layout.setContentsMargins(0, 0, 0, 0)
        prompt_layout.addWidget(QLabel("TELEPROMPTER   /   " + w.s["title"][:38]))
        self.prompt = QTextEdit()
        self.prompt.setPlainText(w.s.get("notes", ""))
        self.prompt.setPlaceholderText("No script. Enter temporary cue notes here.")
        self.prompt.setAccessibleName("Teleprompter notes")
        prompt_layout.addWidget(self.prompt, 1)
        prompt_controls = QFormLayout()
        self.prompt_size = QSpinBox()
        self.prompt_size.setRange(16, 96)
        self.prompt_size.setSuffix(" px")
        self.prompt_size.setAccessibleName("Teleprompter text size")
        self.prompt_size.setValue(
            w.workspace.value("teleprompter/textSize", 21, type=int)
        )
        self.prompt_size.valueChanged.connect(self.set_prompt_size)
        self.apply_prompt_size(self.prompt_size.value())
        prompt_controls.addRow("Text size", self.prompt_size)
        self.speed = QSpinBox()
        self.speed.setRange(0, 180)
        self.speed.setValue(120)
        self.speed.setSuffix(" words/min")
        self.speed.setSpecialValueText("Manual")
        self.speed.setAccessibleName("Teleprompter scroll speed")
        prompt_controls.addRow("Scroll speed", self.speed)
        prompt_layout.addLayout(prompt_controls)
        prompt_tip = QLabel("Set scroll speed to Manual to read at your own pace.")
        prompt_tip.setWordWrap(True)
        prompt_layout.addWidget(prompt_tip)
        self.prompt_dock_layout.addWidget(self.prompt_panel)
        right.addWidget(self.prompt_dock, 1)
        self.prompt_button = QPushButton("Open teleprompter window")
        self.prompt_button.setAutoDefault(False)
        self.prompt_button.setToolTip(
            "Open a resizable window you can move to another display"
        )
        self.prompt_button.clicked.connect(self.open_teleprompter)
        right.addWidget(self.prompt_button)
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
        ink_options = QPushButton("Ink")
        ink_options.setMenu(self.pad.drawing.menu)
        ink_options.setToolTip("Eraser, pen pressure, ink color and width")
        tools.addWidget(ink_options)
        right.addLayout(tools)
        self.notice = QLabel(
            "Screen recording includes visible controls. Move this panel to another monitor or select a window. Pause saves a segment."
        )
        self.notice.setWordWrap(True)
        if is_wayland() and not options["Screen"]:
            self.notice.setText(
                "Wayland unavailable. Check D-Bus, the ScreenCast portal and GStreamer. Use Import for external recordings."
            )
        if voice_only:
            self.setWindowTitle("SlideStudio • Record my voice")
            self.status.setStyleSheet("font-size:17px;font-weight:bold;padding:10px")
            self.status.setText("Microphone only • Ready to test")
            self.notice.setText(
                "Only your microphone will be recorded. Finish and insert adds your voice from the start of this slide."
            )
            if not options["Audio"]:
                self.status.setText(
                    "No microphone found. Check Sound → Input and reopen this window."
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
        if voice_only:
            self.startButton.setEnabled(bool(options["Audio"]))
            self.retake.hide()

    def apply_prompt_size(self, size):
        self.prompt.setStyleSheet(f"font-size:{size}px;padding:10px")

    def set_prompt_size(self, size):
        self.apply_prompt_size(size)
        self.w.workspace.setValue("teleprompter/textSize", size)

    def open_teleprompter(self):
        if self.prompt_window is None:
            window = self.prompt_window = QDialog(
                self, Qt.Window | Qt.WindowMaximizeButtonHint | Qt.WindowCloseButtonHint
            )
            window.setWindowTitle("SlideStudio • Teleprompter")
            window.resize(540, 690)
            QVBoxLayout(window)
            window.finished.connect(self.dock_teleprompter)
        window = self.prompt_window
        window.layout().addWidget(self.prompt_panel)
        self.prompt_panel.show()
        self.prompt_dock.hide()
        self.prompt_button.setText("Show teleprompter window")
        if window.isMinimized():
            window.showNormal()
        window.show()
        window.raise_()
        window.activateWindow()

    def dock_teleprompter(self):
        self.prompt_dock_layout.addWidget(self.prompt_panel)
        self.prompt_panel.show()
        self.prompt_dock.show()
        self.prompt_button.setText("Open teleprompter window")

    def identify_displays(self):
        self.hide_display_labels()
        for number, screen in enumerate(x11.ordered_screens(self.w), 1):
            overlay = QWidget(
                self,
                Qt.Tool
                | Qt.FramelessWindowHint
                | Qt.WindowStaysOnTopHint
                | Qt.WindowTransparentForInput
                | Qt.WindowDoesNotAcceptFocus,
            )
            overlay.setAttribute(Qt.WA_TranslucentBackground)
            overlay.setAttribute(Qt.WA_ShowWithoutActivating)
            layout = QVBoxLayout(overlay)
            badge = QLabel(f"{number}\n{screen.name()}")
            badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet(
                "background:#18283c;color:white;border:3px solid white;"
                "border-radius:18px;padding:18px 42px;font-size:54px;font-weight:bold"
            )
            layout.addWidget(badge, alignment=Qt.AlignCenter)
            overlay.winId()
            overlay.windowHandle().setScreen(screen)
            overlay.setGeometry(screen.geometry())
            overlay.showFullScreen()
            self.display_labels.append(overlay)
        self.display_timer.start(3000)

    def hide_display_labels(self):
        self.display_timer.stop()
        for overlay in self.display_labels:
            overlay.close()
            overlay.deleteLater()
        self.display_labels.clear()

    def update_processing(self):
        prefs = Processing.load(self.w.workspace)
        active = []
        if prefs.noise != "Off":
            active.append(f"Noise suppression ({prefs.noise})")
        if prefs.automatic:
            active.append("Auto volume")
        if prefs.echo:
            active.append("Echo cancellation")
        self.processing_label.setText(" • ".join(active) or "Microphone processing off")

    def check_devices(self):
        from .device_check import DeviceCheck, select

        selected = {
            k: b.currentData() for k, b in self.boxes.items() if b.currentIndex() > 0
        }
        dialog = DeviceCheck(
            self, self.w.workspace, self.options, self.voice_only, selected
        )
        if dialog.exec():
            self.update_processing()
            for key in ("Audio", "Camera"):
                if key in dialog.boxes and (key in selected or self.voice_only):
                    select(self.boxes[key], dialog.boxes[key].currentData())
            if not self.voice_only:
                self.status.setText(
                    "Saved. Select each input you want to record. Off inputs remain off."
                )
        dialog.deleteLater()

    def start(self):
        self.hide_display_labels()
        if self.state not in ("idle", "paused"):
            return
        self.choices = {
            k: self.options[k][b.currentData()]
            for k, b in self.boxes.items()
            if b.currentIndex() > 0 and (not self.voice_only or k == "Audio")
        }
        if not self.choices:
            self.status.setText("Choose at least one source.")
            return
        processing = Processing.load(self.w.workspace)
        try:
            reference = (
                processing.reference(self.w.workspace.value("devices/Speaker", ""))
                if "Audio" in self.choices
                else None
            )
            if not ensure_project(self.w):
                return
            if shutil.disk_usage(self.w.root).free < 512 * 1024**2:
                raise ValueError("At least 512 MiB free space required.")
        except (OSError, RuntimeError, ValueError) as exc:
            from .diagnostic_log import failure

            failure("Recording setup", exc)
            self.status.setWordWrap(True)
            self.status.setText(str(exc))
            return
        for b in self.boxes.values():
            b.setEnabled(False)
        self.checkButton.setEnabled(False)
        self.startButton.setEnabled(False)
        self.stopButton.setEnabled(False)
        self.pauseButton.setEnabled(False)
        try:
            self.session = Session(self.w.root / "recordings")
            self.session.processing = processing
            self.session.reference = reference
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
        self.pad.drawing.finish()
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
                from .diagnostic_log import failure

                failure(f"{k} capture stopped", detail, code=p.returncode)
                if k == "Camera":
                    return self.end(
                        "failed",
                        f"Camera stopped. Try another webcam in Settings → Microphone, speakers and camera, or use Record my voice for audio only.\n{detail} See {log}",
                    )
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
        if self.prompt_window is not None:
            self.prompt_window.close()
        self.hide_display_labels()
        if getattr(self, "audience", None):
            self.audience.close()
        self.timer.stop()
        self.state = "finished" if result else "cancelled"
        super().done(result)


def record_voice(w):
    w.seek(0)
    record(w, voice_only=True)


def record(w, voice_only=False):
    from .platform_support import LINUX, LINUX_ONLY

    if not LINUX:
        return w.error(LINUX_ONLY)
    w.stop()
    try:
        opts = devices("", voice_only=True) if voice_only else x11.sources(w)
        panel = Recorder(w, opts, voice_only=True) if voice_only else Recorder(w, opts)
        if panel.exec():
            insert_segments(
                w,
                panel.segments,
                panel.base,
                panel.corner.currentText(),
                panel.inks,
                not voice_only and panel.retake.isChecked(),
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
    from PySide6.QtWidgets import QInputDialog
    from .ink import Pad

    if getattr(panel, "audience", None) and panel.audience.isVisible():
        panel.audience.close()
        return
    screens = x11.ordered_screens(panel.w)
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
