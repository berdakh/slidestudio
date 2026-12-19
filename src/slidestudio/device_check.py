"""Local Linux device checks. No capture is started by opening the panel."""

import math
import os
import struct
import re
import subprocess
from array import array

from PySide6.QtCore import QProcess, QTimer, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from .platform_support import media_tool
from .diagnostic_log import failure
from .microphone import Processing, REDUCTION
from .platform_support import LINUX

if LINUX:
    import fcntl

RATE = 24000
SECONDS = 5
FRAME = 320 * 180 * 3


def camera_name(path):
    if not LINUX:
        return None

    # VIDIOC_QUERYCAP on Linux amd64. A webcam's metadata node may advertise
    # video in the parent capabilities but not in its own device_caps.
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        try:
            buf = bytearray(104)
            fcntl.ioctl(fd, 0x80685600, buf, True)
        finally:
            os.close(fd)
    except OSError:
        return None
    caps, device = struct.unpack_from("=II", buf, 84)
    effective = device if caps & 0x80000000 else caps
    if not effective & 1:  # V4L2_CAP_VIDEO_CAPTURE, as used by FFmpeg v4l2
        return None
    return buf[16:48].split(b"\0")[0].decode(errors="replace") or "Camera"


def pulse(*args):
    try:
        return subprocess.run(
            ["pactl", *args],
            capture_output=True,
            text=True,
            errors="replace",
            env=dict(os.environ, LC_ALL="C"),
            timeout=1,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def labels(kind, choices):
    if kind not in ("Audio", "System", "Speaker") or not choices:
        return {}
    text = pulse("list", "sinks" if kind == "Speaker" else "sources")
    pairs = re.findall(r"(?m)^\s*Name: ([^\n]+)\n\s*Description: ([^\n]+)", text)
    names = {}
    for key, label in pairs:
        if key in choices:
            names[key] = label if label not in names.values() else f"{label} ({key})"
    return names


def outputs():
    return [
        row.split()[1]
        for row in pulse("list", "short", "sinks").splitlines()
        if len(row.split()) > 1
    ]


def tone():
    samples = array("h")
    for hz in (440, 660, 880):
        for n in range(RATE // 3):
            envelope = min(1, n / 240, (RATE // 3 - n) / 480)
            samples.append(
                round(4000 * envelope * math.sin(2 * math.pi * hz * n / RATE))
            )
        samples.extend([0] * 2400)
    return samples.tobytes()


def select(box, value):
    idx = box.findData(value)
    if idx >= 0:
        box.setCurrentIndex(idx)


def preferred(kind, choices, settings):
    saved = settings.value("devices/" + kind, "")
    if saved in choices:
        return saved
    if kind == "Audio":
        default = pulse("get-default-source")
        if default in choices:
            return default
    return next(iter(choices), "")


def configure_output(audio, settings):
    from PySide6.QtMultimedia import QMediaDevices

    name = settings.value("devices/Speaker", "")
    if name:
        for device in QMediaDevices.audioOutputs():
            if bytes(device.id()).decode(errors="replace") == name:
                audio.setDevice(device)
                break


class DeviceCheck(QDialog):
    def __init__(self, parent, settings, options, voice_only=False, selected=None):
        super().__init__(parent)
        self.settings = settings
        self.options = options
        self.voice_only = voice_only
        self.process = None
        self.buffer = bytearray()
        self.sample = b""
        self.setWindowTitle(
            "Microphone and speakers"
            if voice_only
            else "Microphone, speakers and camera"
        )
        self.resize(660, 360 if voice_only else 620)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        heading = QLabel(
            "Test your audio" if voice_only else "Test your audio and video"
        )
        heading.setStyleSheet("font-size:20px; font-weight:600")
        layout.addWidget(heading)
        form = QFormLayout()
        layout.addLayout(form)
        self.boxes = {}
        self.buttons = {}
        sinks = outputs()
        self.sources = {"Audio": options["Audio"], "Speaker": sinks}
        if not voice_only:
            self.sources["Camera"] = options["Camera"]
        for kind, choices in self.sources.items():
            label, caption = {
                "Audio": ("Microphone", "Test mic · 5 s"),
                "Speaker": ("Speakers", "Play test tone"),
                "Camera": ("Camera", "Preview camera"),
            }[kind]
            box = self.boxes[kind] = QComboBox()
            box.setAccessibleName(label)
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(16)
            if kind == "Speaker":
                box.addItem("System default")
            descriptions = labels(kind, choices)
            for key in choices:
                box.addItem(descriptions.get(key, key), key)
            if not box.count():
                box.setPlaceholderText("No device found")
            value = (selected or {}).get(kind) or preferred(kind, choices, settings)
            if kind != "Speaker" or settings.value("devices/Speaker", "") in sinks:
                select(box, value)
            box.setToolTip(box.currentText())
            box.currentTextChanged.connect(box.setToolTip)
            row = QHBoxLayout()
            row.addWidget(box, 1)
            test = self.buttons[kind] = QPushButton(caption)
            test.setAutoDefault(False)
            test.clicked.connect(lambda checked=False, key=kind: self.test(key))
            row.addWidget(test)
            form.addRow(label, row)
            if kind == "Audio":
                self.level = QProgressBar()
                self.level.setRange(0, 60)
                self.level.setValue(0)
                self.level.setFormat("Input level")
                form.addRow(self.level)
        self.boxes["Audio"].currentIndexChanged.connect(self.clear_sample)
        self.boxes["Speaker"].currentIndexChanged.connect(self.clear_sample)
        prefs = Processing.load(settings)
        self.noise = QComboBox()
        self.noise.addItems(list(REDUCTION))
        self.noise.setCurrentText(prefs.noise)
        self.noise.setAccessibleName("Noise suppression")
        self.automatic = QCheckBox("Auto mic volume")
        self.automatic.setChecked(prefs.automatic)
        self.automatic.setToolTip(
            "Adjust digital voice gain without changing the system input volume."
        )
        self.echo = QCheckBox("Echo cancellation")
        self.echo.setChecked(prefs.echo)
        self.echo.setToolTip(
            "Use the selected speaker monitor as a live reference. No separate track is saved."
        )
        row = QHBoxLayout()
        for widget in (self.noise, self.automatic, self.echo):
            row.addWidget(widget)
        form.addRow("Noise suppression", row)
        self.noise.currentIndexChanged.connect(self.clear_sample)
        self.automatic.toggled.connect(self.clear_sample)
        self.echo.toggled.connect(self.clear_sample)
        form.addRow(
            QLabel(
                "Echo cancellation listens to speaker output while recording. Use headphones if possible."
            )
        )
        self.preview = QLabel("Start preview to check framing and lighting")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(320, 180)
        self.preview.setStyleSheet("background:#191919;color:#dddddd;border-radius:7px")
        if not voice_only:
            layout.addWidget(self.preview, 1)
        self.status = QLabel(
            "Tests start only when clicked. The five-second mic sample stays in memory until you close this window."
        )
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(52)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.replay = QPushButton("Play mic sample")
        self.replay.setAutoDefault(False)
        self.replay.clicked.connect(lambda: self.play(self.sample, "Replay"))
        row.addWidget(self.replay)
        self.stop = QPushButton("Stop test")
        self.stop.clicked.connect(self.cancel)
        row.addWidget(self.stop)
        self.actions = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.actions.accepted.connect(self.accept)
        self.actions.rejected.connect(self.reject)
        row.addWidget(self.actions)
        self.limit = QTimer(self)
        self.limit.setSingleShot(True)
        self.limit.timeout.connect(self.timed_out)
        self.busy(False)
        if not options["Audio"]:
            self.status.setText(
                "No microphone detected. Check Sound → Input, connect the microphone and reopen this panel."
            )

    def timed_out(self):
        if self.process is not None:
            failure(f"{self.kind} test timed out • Check device access")
            self.cancel("Test timed out. Check device access and try again.")

    def clear_sample(self):
        self.sample = b""
        self.replay.setEnabled(False)
        self.level.setValue(0)
        self.level.setFormat("Input level")

    def processing(self):
        return Processing(
            self.noise.currentText(), self.automatic.isChecked(), self.echo.isChecked()
        )

    def busy(self, active):
        for control in (self.noise, self.automatic, self.echo):
            control.setEnabled(not active)
        for key, box in self.boxes.items():
            box.setEnabled(not active and box.count() > 0)
            self.buttons[key].setEnabled(box.isEnabled())
        self.replay.setEnabled(not active and bool(self.sample))
        self.stop.setEnabled(active)

    def test(self, kind):
        if kind == "Speaker":
            return self.play(tone(), kind)
        choice = self.boxes[kind].currentData()
        source = self.options[kind][choice]
        if kind == "Audio":
            prefs = self.processing()
            try:
                source = prefs.arguments(
                    source, prefs.reference(self.boxes["Speaker"].currentData())
                )
            except ValueError as exc:
                failure("Microphone test", exc)
                self.status.setText(str(exc))
                return
        args = [
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            *source,
        ]
        if kind == "Audio":
            self.clear_sample()
            args += [
                "-t",
                str(SECONDS),
                "-ac",
                "1",
                "-ar",
                str(RATE),
                "-f",
                "s16le",
                "pipe:1",
            ]
            self.status.setText(
                "Speak normally for five seconds. Watch the input level."
            )
        else:
            args += [
                "-vf",
                "fps=10,scale=320:180:force_original_aspect_ratio=decrease,pad=320:180:(ow-iw)/2:(oh-ih)/2",
                "-pix_fmt",
                "rgb24",
                "-f",
                "rawvideo",
                "pipe:1",
            ]
            self.status.setText("Opening camera…")
        self.launch(kind, media_tool("ffmpeg"), args)

    def play(self, data, kind):
        speaker = self.boxes["Speaker"]
        args = ["--raw", "--format=s16le", "--channels=1", f"--rate={RATE}"]
        if speaker.currentIndex() > 0:
            args.append("--device=" + speaker.currentData())
        self.status.setText(
            "Playing your sample…"
            if kind == "Replay"
            else "Listen for three rising tones."
        )
        self.launch(kind, "paplay", args, data)

    def launch(self, kind, program, args, data=None):
        if self.process is not None:
            return
        self.buffer.clear()
        self.kind = kind
        self.peak = 0
        p = self.process = QProcess(self)
        self.busy(True)
        p.readyReadStandardOutput.connect(lambda: self.read(p))
        p.finished.connect(lambda code, status: self.finished_test(p, code))
        p.errorOccurred.connect(lambda err: self.failed_start(p, err))
        self.limit.start(12000)
        p.start(program, args)
        if data:
            p.write(data)
            p.closeWriteChannel()

    def failed_start(self, p, err):
        if p is self.process and err == QProcess.FailedToStart:
            failure(
                f"{self.kind} test could not start • Check FFmpeg and pulseaudio-utils"
            )
            self.cancel(
                "Could not start "
                + p.program()
                + ". Check FFmpeg and pulseaudio-utils."
            )

    def read(self, p):
        if p is not self.process:
            return
        block = bytes(p.readAllStandardOutput())
        self.buffer.extend(block)
        if self.kind == "Camera" and len(self.buffer) >= FRAME:
            end = len(self.buffer) // FRAME * FRAME
            frame = bytes(self.buffer[end - FRAME : end])
            del self.buffer[:end]
            image = QImage(frame, 320, 180, 960, QImage.Format_RGB888)
            self.preview.setPixmap(
                QPixmap.fromImage(image).scaled(
                    self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            )
            self.status.setText(
                "Camera preview active. Stop the test before recording."
            )
            self.limit.start(5000)
        elif self.kind == "Audio" and len(block) > 1:
            peak = max(map(abs, array("h", block[: len(block) // 2 * 2])))
            self.peak = max(self.peak, peak)
            db = max(-60, round(20 * math.log10(max(1, peak) / 32768)))
            self.level.setValue(db + 60)
            self.level.setFormat(
                f"{len(self.buffer) / 2 / RATE:.1f} / 5 s   •   {db} dB"
            )

    def finished_test(self, p, code):
        if p is not self.process:
            return
        self.read(p)
        if code:
            detail = (
                bytes(p.readAllStandardError()).decode(errors="replace").strip()[-180:]
            )
            failure(f"{self.kind} test", detail, code=code)
            message = f"{self.kind} test failed. Check permissions or try another device. {detail}"
        elif self.kind == "Audio":
            if len(self.buffer) < RATE * 2 * (SECONDS - 0.25):
                failure("Microphone test stopped early • Check the connection")
                message = "Microphone stopped early. Check the connection."
            else:
                self.sample = bytes(self.buffer)
                message = (
                    "Very quiet or muted. Check Sound → Input."
                    if self.peak < 320
                    else "Signal near clipping. Lower the input volume."
                    if self.peak > 32000
                    else "Sample ready. Play it back to check your voice."
                )
        elif self.kind == "Camera":
            message = "Camera stopped. Check that another app is not using it."
        else:
            message = "Playback finished. If you heard nothing, check the speaker selection and volume."
        self.cancel(message)

    def cancel(self, message="Test stopped."):
        self.limit.stop()
        p, self.process = self.process, None
        if p is not None:
            if p.state() != QProcess.NotRunning:
                p.kill()
                p.waitForFinished(1000)
            p.deleteLater()
        self.buffer.clear()
        self.preview.setText("Camera off")
        self.level.setValue(0)
        self.level.setFormat("Input level")
        self.status.setText(message if isinstance(message, str) else "Test stopped.")
        self.busy(False)

    def done(self, result):
        self.cancel()
        self.clear_sample()
        if result == QDialog.Accepted:
            self.processing().save(self.settings)
            for kind, box in self.boxes.items():
                if box.count():
                    value = (
                        ""
                        if kind == "Speaker" and not box.currentIndex()
                        else box.currentData()
                    )
                    self.settings.setValue("devices/" + kind, value)
        super().done(result)


def show(w):
    from .capture import devices

    w.stop()
    dialog = DeviceCheck(w, w.workspace, devices("640x360"))
    dialog.exec()
    dialog.deleteLater()
