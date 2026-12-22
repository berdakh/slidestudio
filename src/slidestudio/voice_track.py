"""Non-destructive voice ranges and in-place recording."""

import re
import shutil
import subprocess
import time
from copy import deepcopy
from decimal import Decimal

from PySide6.QtCore import QEvent, QObject, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QShortcut, QWindow
from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QFormLayout,
    QLabel, QLineEdit, QMenu, QPushButton, QToolButton, QVBoxLayout,
)

from . import capture, device_check, track_audio
from .design import icon
from .diagnostic_log import failure
from .domain import uid
from .microphone import Processing
from .recording_folders import ensure_project


def timeline_time(frame):
    milliseconds = round(frame * 1000 / 30)
    seconds, millis = divmod(milliseconds, 1000)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


def time_frame(text):
    parts = text.strip().split(":")
    if (
        not 1 <= len(parts) <= 3
        or any(not re.fullmatch(r"[0-9]{1,8}", part) for part in parts[:-1])
        or not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,3})?", parts[-1])
    ):
        raise ValueError("Enter a time like 01:23:45.500 or a number of seconds.")
    seconds = Decimal(parts[-1])
    if len(parts) > 1 and (seconds >= 60 or (len(parts) == 3 and int(parts[1]) >= 60)):
        raise ValueError("Seconds must be below 60 in a timecode. Minutes must be below 60 when hours are included.")
    for index, part in enumerate(reversed(parts[:-1]), 1):
        seconds += int(part) * 60**index
    return round(seconds * 30)


def voice(o):
    return o["kind"] == "Audio" and o.get("recording") == "Audio" and not o.get("group")


def portion(o, a, b, start):
    return dict(
        deepcopy(o), start=start, offset=o["offset"] + a - o["start"], length=b - a
    )


def splice(layers, ids, a, b, insert=(), duration=0):
    """Replace [a,b) in target clips. Preserve gaps, overlaps and source offsets."""
    result = []
    removed = []
    for o in layers:
        left = o["start"]
        right = left + o["length"]
        if o["id"] not in ids or right <= a:
            result.append(o)
            continue
        if o["locked"] or o.get("group"):
            raise ValueError("Unlock or unlink the affected audio first.")
        if left < a:
            result.append(portion(o, left, a, left))
        if max(left, a) < min(right, b):
            removed.append(portion(o, max(left, a), min(right, b), max(left - a, 0)))
        if right > b:
            tail = portion(o, max(left, b), right, max(left, b) + duration - (b - a))
            if left < a:
                tail["id"] = uid()
            result.append(tail)
    result.extend(dict(deepcopy(o), id=uid(), start=a + o["start"]) for o in insert)
    return result, removed


def audio_gap_moves(layers):
    """Plan time shifts for contiguous audio without changing existing overlaps."""
    clips = sorted(
        (clip for clip in layers if clip["kind"] == "Audio"),
        key=lambda clip: clip["start"],
    )
    runs = []
    end = 0
    for clip in clips:
        start = clip["start"]
        if not runs or start > end:
            runs.append([])
            end = start
        runs[-1].append(clip)
        end = max(end, start + clip["length"])

    moves = []
    closed = blocked = 0
    previous_end = None
    for run in runs:
        start = run[0]["start"]
        end = max(clip["start"] + clip["length"] for clip in run)
        gap = 0 if previous_end is None else start - previous_end
        if gap and any(clip["locked"] or clip.get("group") for clip in run):
            blocked += 1
            gap = 0
        if gap:
            closed += 1
            moves.extend((clip, clip["start"] - gap) for clip in run)
        previous_end = end - gap
    return moves, closed, blocked


class InlineMic(QObject):
    def __init__(self, w, row):
        super().__init__(w)
        self.w = w
        self.session = None
        self.button = QPushButton(icon("mic", "#ed5269"), "")
        self.button.setAccessibleName("Record narration at playhead")
        self.button.setToolTip(
            "Record the selected microphone at the playhead. Click again to finish. Esc cancels."
        )
        row.insertWidget(3, self.button)
        self.button.clicked.connect(self.toggle)
        self.timer = QTimer(self)
        self.timer.setInterval(80)
        self.timer.timeout.connect(self.poll)

    def eventFilter(self, obj, e):
        # Prevent switching projects, playback or editing underneath a live take.
        if isinstance(obj, QWindow):
            return False
        if e.type() in (
            QEvent.KeyPress,
            QEvent.KeyRelease,
            QEvent.Shortcut,
            QEvent.MouseButtonPress,
            QEvent.MouseButtonDblClick,
            QEvent.Wheel,
            QEvent.NativeGesture,
            QEvent.TabletPress,
            QEvent.TouchBegin,
            QEvent.Drop,
            QEvent.ContextMenu,
        ):
            if obj is self.button and e.type() == QEvent.MouseButtonPress:
                return False
            if e.type() == QEvent.KeyPress and e.key() == Qt.Key_Escape:
                self.stop(True)
            return True
        return False

    def toggle(self):
        if self.session:
            return self.stop(False)
        w = self.w
        w.stop()
        try:
            choices = capture.devices("", voice_only=True)["Audio"]
            if not choices:
                raise ValueError(
                    "No microphone found. Check Settings → Microphone, speakers and camera."
                )
            key = device_check.preferred("Audio", choices, w.workspace)
            effects = Processing.load(w.workspace)
            ref = effects.reference(w.workspace.value("devices/Speaker", ""))
            if not ensure_project(w):
                return
            if shutil.disk_usage(w.root).free < 512 * 1024**2:
                raise ValueError("At least 512 MiB free space required.")
            session = capture.Session(w.root / "recordings")
            session.processing = effects
            session.reference = ref
            session.start("Audio", choices[key])
        except (
            OSError,
            ValueError,
            RuntimeError,
            subprocess.SubprocessError,
            KeyError,
        ) as exc:
            failure("Microphone start", exc)
            w.statusBar().showMessage(str(exc), 12000)
            return
        self.session = session
        self.origin = (w.root, w.s["id"], w.t)
        self.deadline = None
        self.cancel = False
        self.button.setText("■ Stop 0.0 s")
        self.button.setStyleSheet("background:#b52745;color:white;")
        QApplication.instance().installEventFilter(self)
        self.timer.start()

    def stop(self, cancel):
        if not self.session or self.deadline:
            return
        self.deadline = time.monotonic() + 5
        self.cancel = cancel
        self.session.stop()
        self.button.setText("Finishing…")

    def poll(self):
        w = self.w
        s = self.session
        _, proc, path, _ = s.jobs[0]
        root, slide, base = self.origin
        if not s.done():
            if self.deadline:
                if time.monotonic() > self.deadline:
                    proc.kill()
            else:
                elapsed = time.monotonic() - s.epoch
                self.button.setText(f"■ Stop {elapsed:.1f} s")
                w.statusBar().showMessage(
                    f"Recording microphone • {capture.meter(s.folder) - 60} dB • Esc cancels"
                )
                w.seek(base + int(elapsed * 30))
            return
        self.timer.stop()
        QApplication.instance().removeEventFilter(self)
        self.session = None
        self.button.setText("")
        self.button.setStyleSheet("")
        if self.cancel:
            w.seek(base)
            w.statusBar().showMessage("Take cancelled. No clip inserted.", 5000)
            return
        if proc.returncode or not self.deadline or root != w.root or slide != w.s["id"]:
            failure(
                "Microphone stopped unexpectedly • Check the take Audio.log",
                code=proc.returncode,
            )
            w.statusBar().showMessage(
                f"Recording stopped unexpectedly. See {path.with_suffix('.log')}", 18000
            )
            return
        try:
            capture.insert_segments(w, [[("Audio", path, 0)]], base, "Top right")
            w.seek(base + w.layers[-1]["length"])
            w.statusBar().showMessage("Voice take added • Undo removes it", 5000)
        except (
            OSError,
            ValueError,
            RuntimeError,
            subprocess.SubprocessError,
            KeyError,
        ) as exc:
            failure("Insert microphone take", exc)
            w.statusBar().showMessage(f"{exc} • Original kept in {s.folder}", 20000)


class VoiceRanges:
    def __init__(self, w, row):
        self.w = w
        self.rows = []
        self.selected = None
        self.anchor = None
        self.clipboard = None
        self.mic = InlineMic(w, row)
        self.audio_drop = track_audio.AudioDrop(w)
        self.range = QToolButton()
        self.range.setText("Range")
        self.range.setCheckable(True)
        self.range.setPopupMode(QToolButton.MenuButtonPopup)
        self.range.setToolTip(
            "Click to drag a range, or open the arrow menu to enter exact times and cut audio."
        )
        row.insertWidget(4, self.range)
        self.button = QPushButton("Audio")
        row.insertWidget(5, self.button)
        self.show_all = QPushButton("Show all layers")
        self.show_all.setCheckable(True)
        self.show_all.setToolTip("Switch between audio tracks and all timed slide layers.")
        self.show_all.toggled.connect(self.refresh)
        row.insertWidget(6, self.show_all)
        self.empty = QLabel("Drop MP3 or WAV here, or click the microphone to record.")
        self.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        QVBoxLayout(w.tracks.viewport()).addWidget(self.empty)
        self.menu = QMenu(self.button)
        self.button.setMenu(self.menu)
        self.menu.addAction("Import audio at playhead…", lambda: track_audio.import_tracks(w))
        self.export_action = self.menu.addAction("Export voice track…", self.export_current)
        self.menu.addSeparator()
        self.combined = self.menu.addAction("Single Voice track")
        self.combined.setCheckable(True)
        self.combined.toggled.connect(self.refresh)
        self.menu.addSeparator()
        manual = self.menu.addAction("Select range by dragging")
        manual.setCheckable(True)
        manual.toggled.connect(self.range.setChecked)
        self.range.toggled.connect(manual.setChecked)
        self.enter_time = self.menu.addAction("Enter time range…", self.enter_time_range)
        self.play_selection = self.menu.addAction("Play selected range", self.play_selected_range)
        self.zoom_selection = self.menu.addAction("Zoom to selected range", self.zoom_to_selection)
        self.menu.addAction("Fit entire timeline", lambda: w.lanes.set_zoom(1))
        self.menu.addSeparator()
        self.split_range = self.menu.addAction("Split selected range", w.split)
        self.cut = self.menu.addAction("Cut range", lambda: self.edit("cut"))
        self.delete = self.menu.addAction("Delete range", lambda: self.edit("delete"))
        self.paste = self.menu.addAction(
            "Paste at playhead", lambda: self.edit("paste")
        )
        self.menu.addAction("Clear selection", self.clear)
        self.menu.addSeparator()
        self.close_gap = self.menu.addAction("Close gap before clip", self.close_gap_before_clip)
        self.close_all = self.menu.addAction("Close all audio gaps", self.close_all_gaps)
        compact = QPushButton("Close gaps")
        compact.setAccessibleName("Close all audio gaps")
        compact.setToolTip("Close gaps between audio clips on this slide. Ctrl+Z undoes the edit.")
        compact.clicked.connect(self.close_all_gaps)
        row.insertWidget(6, compact)
        self.move_up = self.menu.addAction("Move clip up", lambda: self.move_clip(-1))
        self.move_down = self.menu.addAction("Move clip down", lambda: self.move_clip(1))
        self.menu.aboutToShow.connect(self.prepare)
        range_menu = QMenu(self.range)
        range_menu.addActions([self.enter_time, self.zoom_selection, self.split_range, self.cut, self.delete])
        range_menu.aboutToShow.connect(self.prepare)
        self.range.setMenu(range_menu)
        for keys, operation in (("Ctrl+X", "cut"), ("Ctrl+V", "paste")):
            shortcut = QShortcut(QKeySequence(keys), w.tracks)
            shortcut.setContext(Qt.WidgetShortcut)
            shortcut.activated.connect(lambda op=operation: self.edit(op))
        w.tracks.setToolTip(
            w.tracks.toolTip() + " Drag the middle of an audio clip to move it with Range off. Shift-drag to select a range."
        )

    def export_current(self):
        if self.w.obj and self.w.obj["kind"] == "Audio":
            idx = self.w.index
            track_audio.export_tracks(self.w, self.rows if idx in self.rows else [idx])

    def prepare(self):
        obj = self.w.obj
        self.export_action.setEnabled(bool(obj and obj["kind"] == "Audio"))
        self.enter_time.setEnabled(bool(obj and obj["kind"] == "Audio"))
        self.play_selection.setEnabled(bool(self.selected))
        self.zoom_selection.setEnabled(bool(self.selected))
        self.split_range.setEnabled(bool(
            self.selected and self.selected[0] == self.w.index and obj and not obj["locked"]
        ))
        self.close_gap.setEnabled(self.gap_target() is not None)
        self.move_up.setEnabled(self.clip_move_target(-1) is not None)
        self.move_down.setEnabled(self.clip_move_target(1) is not None)
        self.cut.setEnabled(bool(self.selected))
        self.delete.setEnabled(bool(self.selected))
        self.paste.setEnabled(bool(self.clipboard and self.clipboard[0] == self.w.root))

    def gap_target(self):
        w = self.w
        clip = w.obj
        if (
            not clip or clip["kind"] != "Audio" or clip["locked"]
            or clip.get("group") or w.index in self.rows
        ):
            return None
        previous_end = max(
            (other["start"] + other["length"] for other in w.layers
             if other is not clip and other["kind"] == "Audio"
             and other["start"] <= clip["start"]),
            default=clip["start"],
        )
        return previous_end if previous_end < clip["start"] else None

    def close_gap_before_clip(self):
        target = self.gap_target()
        if target is None:
            return
        w = self.w
        w.stop()
        w.before()
        w.obj["start"] = target
        w.redraw()
        w.seek(target)
        w.lanes.magnify(1)
        w.backup()
        w.statusBar().showMessage("Audio gap closed. Ctrl+Z restores the clip’s position.", 5000)

    def close_all_gaps(self):
        w = self.w
        moves, closed, blocked = audio_gap_moves(w.layers)
        message = f"Audio gaps closed: {closed}. Ctrl+Z undoes the edit." if moves else "No audio gaps to close."
        if blocked:
            message += f" Gaps before locked or linked audio left in place: {blocked}."
        if moves:
            w.stop()
            w.before()
            for clip, start in moves:
                clip["start"] = start
            w.redraw()
            w.seek(moves[0][1])
            w.lanes.magnify(1)
            w.backup()
        w.statusBar().showMessage(message, 6000)

    def clip_move_target(self, direction):
        w = self.w
        if not w.obj or w.obj["kind"] != "Audio" or w.obj["locked"] or w.index in self.rows:
            return None
        boundary = -1 if direction < 0 else len(w.layers)
        return next(
            (i for i in range(w.index + direction, boundary, direction)
             if not w.tracks.isRowHidden(i)),
            None,
        )

    def move_clip(self, direction):
        target = self.clip_move_target(direction)
        if target is not None:
            self.w.move(target - self.w.index)

    def clear(self):
        self.anchor = self.selected = None
        self.update_selection()

    def update_selection(self):
        if self.selected:
            _, start, end = self.selected
            self.button.setText(f"Audio · {(end - start) / 30:.2f} s")
            self.button.setToolTip(f"Selected range   {timeline_time(start)} – {timeline_time(end)}")
        else:
            self.button.setText("Audio")
            self.button.setToolTip("Import or export audio, select a range, or zoom the timeline.")
        self.w.tracks.viewport().update()

    def play_selected_range(self):
        if self.selected:
            self.w.stop()
            self.w.toggle_timeline()

    def zoom_to_selection(self):
        if self.selected:
            self.w.lanes.fit_range(*self.selected[1:])

    def enter_time_range(self):
        w = self.w
        clip = w.obj
        if not clip or clip["kind"] != "Audio":
            return w.statusBar().showMessage("Select an audio clip first.", 5000)
        idx = w.index
        w.stop()
        group = [w.layers[i] for i in self.rows] if idx in self.rows else [clip]
        first = min(o["start"] for o in group)
        last = min(w.s["frames"], max(o["start"] + o["length"] for o in group))
        if first >= last:
            return w.statusBar().showMessage("This clip is outside the slide timeline.", 5000)
        start = max(first, min(last - 1, w.t))
        end = min(last, start + 150)
        if self.selected and self.selected[0] == idx:
            _, start, end = self.selected

        dialog = QDialog(w)
        dialog.setWindowTitle("Audio time range")
        form = QFormLayout(dialog)
        form.addRow(QLabel(f"Clip bounds   {timeline_time(first)} – {timeline_time(last)}"))
        start_input = QLineEdit(timeline_time(start))
        end_input = QLineEdit(timeline_time(end))
        for field in (start_input, end_input):
            field.setMaxLength(32)
            field.setPlaceholderText("HH:MM:SS.mmm or seconds")
        form.addRow("Start", start_input)
        form.addRow("End", end_input)
        message = QLabel()
        message.setWordWrap(True)
        form.addRow(message)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        ok = buttons.button(QDialogButtonBox.Ok)
        ok.setText("Select and zoom")
        cut = buttons.addButton("Cut range", QDialogButtonBox.ActionRole)
        form.addRow(buttons)
        cut_requested = False

        def cut_now():
            nonlocal cut_requested
            cut_requested = True
            dialog.accept()

        cut.clicked.connect(cut_now)

        def bounds():
            a, b = time_frame(start_input.text()), time_frame(end_input.text())
            if not first <= a < b <= last:
                raise ValueError("Choose a start before the end, within the clip bounds.")
            if not any(o["start"] < b and o["start"] + o["length"] > a for o in group):
                raise ValueError("Select a range containing audio.")
            return a, b

        def validate():
            try:
                a, b = bounds()
            except ValueError as error:
                message.setText(str(error))
                ok.setEnabled(False)
                cut.setEnabled(False)
            else:
                message.setText(f"Selected duration   {(b - a) / 30:.2f} s")
                ok.setEnabled(True)
                cut.setEnabled(True)

        start_input.textChanged.connect(validate)
        end_input.textChanged.connect(validate)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        validate()
        start_input.selectAll()
        if dialog.exec():
            a, b = bounds()
            self.selected = (idx, a, b)
            w.seek(a)
            self.zoom_to_selection()
            self.update_selection()
            if cut_requested:
                self.edit("cut")
        dialog.deleteLater()

    def refresh(self):
        w = self.w
        self.clear()
        self.rows = (
            [i for i, o in enumerate(w.layers) if voice(o)]
            if self.combined.isChecked()
            else []
        )
        all_layers = self.show_all.isChecked()
        self.show_all.setText("Audio only" if all_layers else "Show all layers")
        grouped = set(self.rows[1:])
        visible = 0
        for i in range(w.tracks.count()):
            hidden = i in grouped or (not all_layers and w.layers[i]["kind"] != "Audio")
            w.tracks.setRowHidden(i, hidden)
            visible += not hidden
        self.empty.setVisible(not visible and not all_layers)
        self.w.lanes.ruler.update()

    def paint(self, p, r, idx):
        w = self.w
        x, k, first = w.lanes.mapping()

        def px(t):
            return x + (t - first) * k

        p.save()
        if self.rows and idx == self.rows[0]:
            p.fillRect(r, QColor("#2b2b2b" if w.dark else "#eef2fa"))
            p.setPen(QColor("#eeeeee" if w.dark else "#2e4361"))
            p.drawText(9, r.y() + 30, f"Voice  •  {len(self.rows)} takes")
            p.setClipRect(x, r.y(), r.width() - x, 50)
            for i in self.rows:
                o = w.layers[i]
                a, b = px(o["start"]), px(o["start"] + o["length"])
                if b < x or a > r.right():
                    continue
                p.fillRect(QRectF(a, r.y() + 3, b - a, 44), QColor(123, 220, 193, 180))
                p.fillRect(round(a), r.y() + 3, 2, 44, QColor("#326f64"))
                path = w.data["assets"].get(o["asset"], {}).get("path")
                if path:
                    w.lanes.tiles.peaks(
                        p, o, w.root / path, a, b, k, x, r.right(), r.y()
                    )
            p.fillRect(round(px(w.t)), r.y(), 2, 50, QColor("#e74364"))
        if self.selected and self.selected[0] == idx:
            _, a, b = self.selected
            p.setClipRect(x, r.y(), r.width() - x, 50)
            p.fillRect(QRectF(px(a), r.y(), (b - a) * k, 50), QColor(41, 75, 187, 115))
            for t, color in [(a, "#fcba42"), (b, "#ff7864")]:
                p.fillRect(round(px(t)) - 1, r.y(), 3, 50, QColor(color))
                p.fillRect(round(px(t)) - 5, r.y(), 11, 10, QColor(color))
        p.restore()

    def track_menu(self, idx, frame):
        w = self.w
        self.prepare()
        menu = QMenu(w.tracks)
        menu.setAttribute(Qt.WA_DeleteOnClose)
        targets = [idx]
        if idx in self.rows:
            targets = [
                i
                for i in self.rows
                if frame is None
                or w.layers[i]["start"]
                <= frame
                < w.layers[i]["start"] + w.layers[i]["length"]
            ]
        below = max(self.rows) if idx in self.rows else idx
        menu.addAction("Import audio below at playhead…", lambda: track_audio.import_tracks(w, below))
        if idx in self.rows and len(self.rows) > 1:
            menu.addAction("Export combined Voice track…", lambda: track_audio.export_tracks(w, self.rows))
        for i in targets:
            label = "Export voice track…" if len(targets) == 1 else f"Export take {i + 1} • {w.layers[i]['text'][:42]}…"
            menu.addAction(label).triggered.connect(
                lambda checked=False, index=i: track_audio.export_tracks(w, [index])
            )
        menu.addSeparator()
        menu.addActions([
            self.enter_time, self.zoom_selection, self.split_range, self.cut, self.delete, self.paste,
        ])
        menu.addActions([self.close_gap, self.close_all, self.move_up, self.move_down])
        menu.addSeparator()
        for i in targets:
            o = w.layers[i]
            label = (
                "Delete voice track"
                if len(targets) == 1
                else f"Delete voice track {i + 1} • {o['text'][:42]} • {o['start'] / 30:.2f} s"
            )
            blocked = o["locked"] or o.get("group")
            if blocked:
                label += " (locked)" if o["locked"] else " (linked)"
            action = menu.addAction(label)
            action.setEnabled(not blocked)
            action.triggered.connect(
                lambda checked=False, clip=o: self.remove_take(clip)
            )
        menu.addSeparator()
        menu.addAction(self.combined)
        if hasattr(w, "timeline_commands"):
            menu.addMenu("More timeline tools").addActions(w.timeline_commands.actions())
        return menu

    def remove_take(self, clip):
        w = self.w
        idx = next((i for i, o in enumerate(w.layers) if o is clip), None)
        if (
            idx is None
            or clip["kind"] != "Audio"
            or clip["locked"]
            or clip.get("group")
        ):
            return
        w.stop()
        w.before()
        w.layers.pop(idx)
        w.index = -1
        w.redraw()
        w.backup()
        w.statusBar().showMessage("Voice track removed • Ctrl+Z restores it", 6000)

    def handle(self, e):
        w = self.w
        px = e.position().x()
        x, k, _ = w.lanes.mapping()
        t = max(0, min(w.s["frames"], w.lanes.frame(px)))
        if self.anchor is not None:
            idx, origin = self.anchor
            a, b = sorted((origin, t))
            self.selected = (idx, a, b) if a != b else None
            self.update_selection()
            w.statusBar().showMessage(
                f"Voice range • {a / 30:.2f} – {b / 30:.2f} s • Right-click to edit",
                5000,
            )
            if e.type() == QEvent.MouseButtonRelease:
                self.anchor = None
                w.seek(a)
            return True
        if e.type() != QEvent.MouseButtonPress:
            return False
        idx = w.tracks.indexAt(e.position().toPoint()).row()
        if (
            idx < 0
            or idx >= len(w.layers)
            or (px < x and e.button() != Qt.RightButton)
            or w.layers[idx]["kind"] != "Audio"
        ):
            self.clear()
            return False
        if e.button() == Qt.RightButton:
            if not self.selected or self.selected[0] != idx:
                self.clear()
                w.tracks.setCurrentRow(idx)
                if px >= x:
                    w.seek(t)
            self.track_menu(idx, t if px >= x else None).popup(
                e.globalPosition().toPoint()
            )
            return True
        if self.selected and self.selected[0] == idx:
            _, a, b = self.selected
            if min(abs(t - a), abs(t - b)) * k <= 7:
                self.anchor = (idx, b if abs(t - a) < abs(t - b) else a)
                return True
        self.clear()
        if (
            idx in self.rows
            or self.range.isChecked()
            or e.modifiers() & Qt.ShiftModifier
        ):
            w.tracks.setCurrentRow(idx)
            w.seek(t)
            w.tracks.setFocus()
            self.anchor = (idx, t)
            return True
        return False

    def edit(self, mode):
        w = self.w
        w.stop()
        if mode == "paste":
            if not self.clipboard or self.clipboard[0] != w.root:
                return
            _, insert, duration = self.clipboard
            if any(o["asset"] and o["asset"] not in w.data["assets"] for o in insert):
                w.statusBar().showMessage("Audio no longer in project.", 5000)
                return
            a = b = w.t
            idx = w.index
        else:
            if not self.selected:
                return
            idx, a, b = self.selected
            insert, duration = [], 0
        rows = (
            self.rows
            if idx in self.rows
            else (
                [idx]
                if 0 <= idx < len(w.layers) and w.layers[idx]["kind"] == "Audio"
                else []
            )
        )
        ids = {w.layers[i]["id"] for i in rows}
        try:
            result, removed = splice(w.layers, ids, a, b, insert, duration)
        except ValueError as exc:
            w.statusBar().showMessage(str(exc), 6000)
            return
        if not insert and not removed:
            w.statusBar().showMessage("Select a range containing audio.", 5000)
            return
        if mode == "cut":
            self.clipboard = (w.root, removed, b - a)
        original_ids = {o["id"] for o in w.layers}
        w.before()
        w.layers[:] = result
        w.s["frames"] = max(
            [w.s["frames"]]
            + [o["start"] + o["length"] for o in result if o["kind"] == "Audio"]
        )
        w.index = next(
            (
                i
                for i, o in enumerate(result)
                if o["start"] == a
                and (o["id"] in ids or (not insert and o["id"] not in original_ids))
            ),
            next(
                (
                    i
                    for i, o in enumerate(result)
                    if voice(o) and self.combined.isChecked()
                ),
                -1,
            ),
        )
        first = w.lanes.scroll.value()
        w.redraw()
        w.seek(a)
        if first <= a < first + w.lanes.span():
            w.lanes.scroll.setValue(first)
        w.backup()
