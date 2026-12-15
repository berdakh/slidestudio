from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QSpinBox,
    QCheckBox,
    QComboBox,
    QLabel,
    QMessageBox,
    QInputDialog,
    QMenu,
    QPushButton,
)
from PySide6.QtCore import QElapsedTimer, QTimer, Qt
from PySide6.QtGui import QPainter, QPixmap
from . import editing as ed, persistence as db, media
from .domain import uid, layer
from .assistant_ui import run


def panel(w):
    o = w.obj
    if not o or o["locked"]:
        return w.error("Choose an unlocked layer.")
    d = QDialog(w)
    d.setWindowTitle("Clip settings")
    form = QFormLayout(d)
    curve = QComboBox()
    curve.addItems(["Linear", "Smooth", "Ease in", "Ease out", "Hold"])
    curve.setCurrentText(o.get("curve", "Linear"))
    form.addRow("Keyframe interpolation", curve)
    fields = {}
    for key, label, default, limit in [
        ("fade_in", "Fade in • frames", 0, o["length"]),
        ("fade_out", "Fade out • frames", 0, o["length"]),
        ("opacity", "Opacity %", 100, 100),
        ("wipe", "Wipe in • frames", 0, o["length"]),
        ("crop", "Crop each edge %", 0, 45),
    ]:
        if (
            key in ("opacity", "wipe")
            and o["kind"] == "Audio"
            or key == "crop"
            and o["kind"] not in ("Image", "Video")
        ):
            continue
        b = fields[key] = QSpinBox()
        b.setRange(0, limit)
        b.setValue(o.get(key, default))
        form.addRow(label, b)
    if o["kind"] in ("Video", "Image"):
        for key, title in [("circle", "Round mask"), ("mirror", "Mirror horizontally")]:
            b = fields[key] = QCheckBox()
            b.setChecked(o.get(key, False))
            form.addRow(title, b)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.accepted.connect(d.accept)
    buttons.rejected.connect(d.reject)
    form.addRow(buttons)
    if d.exec():
        w.before()
        o["curve"] = curve.currentText()
        o.update(
            {
                key: b.isChecked() if isinstance(b, QCheckBox) else b.value()
                for key, b in fields.items()
            }
        )
        if o.get("circle"):
            o["w"] = o["h"] = min(o["w"], o["h"])
        w.redraw()


def slide_transition(w):
    from .render import paint

    w.stop()
    slide = w.s
    frames = slide["frames"]
    limit = min(90, frames // 2)
    dialog = QDialog(w)
    dialog.setWindowTitle("Slide transition")
    form = QFormLayout(dialog)

    effect = QComboBox()
    effect.addItem("None")
    effect.addItem("Fade black", "black")
    effect.addItem("Fade white", "white")
    if slide.get("dip") and limit:
        effect.setCurrentIndex(2 if slide.get("dip_color") == "white" else 1)
    effect.setEnabled(bool(limit))
    form.addRow("Effect", effect)

    duration = QSpinBox()
    duration.setRange(1, max(1, limit))
    duration.setValue(slide.get("dip") or 12)
    duration.setSuffix(" frames")
    duration.setAccessibleName("Duration per edge")
    form.addRow("Duration per edge", duration)

    picture = QLabel()
    picture.setAccessibleName("Slide transition preview")
    picture.setAlignment(Qt.AlignCenter)
    form.addRow(picture)
    preview = QPushButton("Preview")
    preview.setAutoDefault(False)
    form.addRow(preview)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)

    decoder = media.Decoder()
    timer = QTimer(dialog)
    timer.setTimerType(Qt.PreciseTimer)
    clock = QElapsedTimer()
    preview_frames = []

    def show_frame(t, fade):
        pixmap = QPixmap(480, 270)
        with QPainter(pixmap) as painter:
            painter.scale(0.25, 0.25)
            paint(
                painter,
                dict(slide, dip=fade, dip_color=effect.currentData()),
                w.data,
                w.root,
                t,
                decoder=decoder,
            )
        picture.setPixmap(pixmap)

    def reset_preview():
        timer.stop()
        enabled = bool(effect.currentData())
        duration.setEnabled(enabled)
        preview.setEnabled(enabled)
        show_frame(min(duration.value(), frames - 1), 0)

    def advance():
        index = min(clock.elapsed() * 30 // 1000, len(preview_frames) - 1)
        show_frame(preview_frames[index], duration.value())
        if index == len(preview_frames) - 1:
            timer.stop()

    def play_preview():
        fade = duration.value()
        hold = min(12, frames - 2 * fade)
        preview_frames[:] = [*range(fade + hold), *range(frames - fade, frames)]
        clock.start()
        show_frame(0, fade)
        timer.start(33)

    effect.currentIndexChanged.connect(reset_preview)
    duration.valueChanged.connect(reset_preview)
    timer.timeout.connect(advance)
    preview.clicked.connect(play_preview)
    reset_preview()
    accepted = dialog.exec()
    timer.stop()
    decoder.clear()
    color = effect.currentData()
    fade = duration.value() if color else 0
    white = color == "white"
    if accepted and (fade, white) != (
        slide.get("dip", 0),
        slide.get("dip_color") == "white",
    ):
        frame = w.t
        w.before()
        slide["dip"] = fade
        if white:
            slide["dip_color"] = "white"
        else:
            slide.pop("dip_color", None)
        w.refresh()
        w.seek(frame)
    dialog.deleteLater()


def setup(w):
    from . import track_audio

    menu = w.menuBar().addMenu("Timeline")
    w.timeline_commands = menu
    menu.addAction("Import audio at playhead…", lambda: track_audio.import_tracks(w))
    menu.addSeparator()

    def edit(action):
        w.stop()
        o = w.obj
        if not o or o["locked"]:
            return w.error("Select an unlocked clip.")
        if action == "Link":
            choices = [
                f"{i + 1}   {q['kind']} • {q['text'][:32]}"
                for i, q in enumerate(w.layers)
                if q != o and not q["locked"]
            ]
            if not choices:
                return w.error("Add another unlocked clip first.")
            name, ok = QInputDialog.getItem(
                w, "Link for moves and splits", "Choose another clip", choices, 0, False
            )
            if not ok:
                return
            pair = w.layers[int(name.split()[0]) - 1]
            group = ed.linked(w.layers, o) + ed.linked(w.layers, pair)
            if any(q["locked"] for q in group):
                return w.error("Unlock all linked layers.")
            w.before()
            key = uid()
            for q in group:
                q["group"] = key
        elif action == "Ripple delete":
            if (
                QMessageBox.question(
                    w,
                    "Ripple delete",
                    "Remove this time interval across all layers and close the gap?",
                )
                != QMessageBox.Yes
            ):
                return
            w.before()
            try:
                ed.ripple(w.s, o["start"], o["start"] + o["length"])
            except ValueError as e:
                return w.error(e)
            w.index = -1
        elif action == "Set keyframe":
            if o["kind"] == "Audio":
                return w.error("Choose a visual clip.")
            w.before()
            try:
                ed.add_key(o, w.t)
            except ValueError as e:
                return w.error(e)
        elif action == "Clear keys":
            w.before()
            o.pop("keys", None)
        elif action == "Unlink":
            w.before()
            o.pop("group", None)
        elif action in ("Mute", "Solo"):
            if not w.data["assets"].get(o["asset"], {}).get("audio") or o.get(
                "detached"
            ):
                return w.error("Select an audio-bearing clip.")
            w.before()
            o[action.lower()] = not o.get(action.lower())
        elif action == "Freeze":
            if o["kind"] != "Video" or not o["start"] <= w.t < o["start"] + o["length"]:
                return w.error("Position the playhead on a video clip.")
            path = w.root / w.data["assets"][o["asset"]]["path"]
            im = w.decoder(path, o["offset"] + w.t - o["start"])
            if im.isNull():
                return w.error("Cannot decode frame.")
            db.prepare(w.root)
            dest = w.root / "proxies" / (uid() + ".png")
            if not im.save(str(dest)):
                return w.error("Cannot save frame.")
            w.before()
            key = db.ingest(w.root, dest, w.data, {})
            snap = dict(
                o,
                kind="Image",
                text="Freeze frame",
                asset=key,
                id=uid(),
                start=w.t,
                offset=0,
                length=min(90, w.s["frames"] - w.t),
                group="",
                keys=[],
                motion="none",
                solo=False,
            )
            w.layers.insert(w.index + 1, snap)
            w.index += 1
        w.redraw()

    def speed():
        w.stop()
        o = w.obj
        if not o or o["locked"] or o["kind"] not in ("Video", "Audio"):
            return w.error("Select unlocked audio or video.")
        if o.get("group"):
            return w.error("Unlink the clip before changing speed.")
        speed, ok = QInputDialog.getItem(
            w,
            "Change speed",
            "Render a new copy of this trim",
            ["0.5", "0.75", "1.25", "1.5", "2.0"],
            0,
            False,
        )
        if not ok:
            return
        meta = w.data["assets"][o["asset"]]

        def done(name, folder):
            path = folder / name
            info = media.probe(path)
            w.before()
            key = db.ingest(w.root, path, w.data, info)
            o.update(
                asset=key,
                start=o["start"],
                offset=0,
                length=info["frames"],
                text=speed + "× " + o["text"],
            )
            for k in o.get("keys", []):
                k["time"] = round((k["time"] - previous) / float(speed))
            w.s["frames"] = max(w.s["frames"], o["start"] + o["length"])
            for item in w.layers:
                if item.get("deck"):
                    item["length"] = max(1, w.s["frames"] - item["start"])
            w.redraw()

        previous = o["offset"]
        run(
            w,
            dict(
                mode="speed",
                kind=o["kind"],
                path=str(w.root / meta["path"]),
                offset=previous,
                length=o["length"],
                speed=float(speed),
                audio=meta["audio"] and not o.get("detached"),
            ),
            done,
        )

    def marker():
        marks = w.s.get("markers", [])
        current = next((m for m in marks if m["time"] == w.t), None)
        text, ok = QInputDialog.getText(
            w,
            "Marker",
            "Name • clear to remove",
            text=current["label"] if current else "",
        )
        if ok:
            w.before()
            w.s["markers"] = [m for m in marks if m != current] + (
                [dict(time=w.t, label=text)] if text else []
            )
            w.lanes.repaint()

    def jump():
        marks = sorted(w.s.get("markers", []), key=lambda m: m["time"])
        if not marks:
            return w.error("Add a marker first.")
        choice, ok = QInputDialog.getItem(
            w,
            "Go to marker",
            "Slide markers",
            [f"{m['time']}   {m['label']}" for m in marks],
            0,
            False,
        )
        if ok:
            w.seek(int(choice.split()[0]))

    def play():
        w.seek(0)
        w.continuous = True
        w.toggle()

    callbacks = {
        "Clip settings": lambda: panel(w),
        "Speed": speed,
        "Marker": marker,
        "Jump to marker": jump,
        "Slide fade": lambda: slide_transition(w),
        "Play through": play,
    }
    for label in (
        "Mute",
        "Solo",
        "Link",
        "Unlink",
        "Ripple delete",
        "Set keyframe",
        "Clear keys",
        "Freeze",
    ):
        callbacks[label] = lambda label=label: edit(label)
    for label, fn in callbacks.items():
        a = menu.addAction(label)
        a.triggered.connect(lambda _, f=fn: f())
        w.commands[label] = a

    def popup(p):
        index = w.tracks.indexAt(p)
        if index.isValid():
            # X11 can send a context event after the audio mouse press.
            if w.layers[index.row()]["kind"] == "Audio" and hasattr(w, "voice_ranges"):
                if QApplication.activePopupWidget() is None:
                    w.tracks.setCurrentRow(index.row())
                    ranges = w.voice_ranges
                    frame = w.lanes.frame(p.x()) if p.x() >= w.lanes.mapping()[0] else None
                    ranges.track_menu(index.row(), frame).popup(w.tracks.viewport().mapToGlobal(p))
                return
            w.tracks.setCurrentRow(index.row())
            o = w.obj
            key = w.lanes.key_at(o, p.x(), p.y() - w.tracks.visualRect(index).y())
            if key and p.x() >= w.lanes.mapping()[0] and not o["locked"]:
                m = QMenu(w)
                from .tutorial import menu_tips

                remove = m.addAction("Remove keyframe")
                menu_tips(m)
                if m.exec(w.tracks.viewport().mapToGlobal(p)) == remove:
                    w.before()
                    o["keys"].remove(key)
                    w.redraw()
                m.deleteLater()
                return
        menu.exec(w.tracks.viewport().mapToGlobal(p))

    w.tracks.setContextMenuPolicy(Qt.CustomContextMenu)
    w.tracks.customContextMenuRequested.connect(popup)
