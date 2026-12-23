from .platform_support import media_tool
from .ui import *
from . import media, editing
from .domain import uid
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
import time


class Studio(Editor):
    def __init__(self):
        self.continuous = False
        self.playback_range = None
        self.players = {}
        self.meters = {}
        self.tick = QTimer()
        self.tick.setInterval(20)
        super().__init__()
        self.decoder = media.Decoder()
        from .assistant_ui import setup

        setup(self)
        self.peaks = {}
        from . import lecture

        lecture.setup(self)
        self.action("Import", self.add_media, "Ctrl+I")
        menu = self.menuBar().addMenu("Media")
        menu.addAction("Import onto current slide", lambda: self.add_media(False))
        menu.addAction("Import as new slides…", lambda: self.add_media(True))
        menu.addAction("Detach audio", self.detach_audio)
        self.setAcceptDrops(True)
        from .capture import record

        self.action("● Record", lambda: record(self))
        self.action("Export MP4", self.publish)
        anchor = self.bar.actions()[1]
        for label in ("Open deck", "Narrate", "● Record", "Save", "Export MP4"):
            action = next(a for a in self.bar.actions() if a.text() == label)
            self.bar.removeAction(action)
            self.bar.insertAction(anchor, action)
        self.bar.insertSeparator(anchor)
        self.tracks.viewport().installEventFilter(self)
        self.tracks.installEventFilter(self)
        row = QHBoxLayout()
        self.timeline.insertLayout(0, row)
        for label, fn in [
            ("◀", lambda: self.seek(self.t - 1)),
            ("Play / Pause", self.toggle_timeline),
            ("▶", lambda: self.seek(self.t + 1)),
            ("Split", self.split),
            ("Detach audio", self.detach_audio),
        ]:
            b = QPushButton(label)
            b.clicked.connect(lambda checked=False, f=fn: f())
            row.addWidget(b)
        self.slider = QSlider(Qt.Horizontal)
        row.addWidget(self.slider, 1)
        self.clock = QLabel()
        row.addWidget(self.clock)
        self.slider.valueChanged.connect(self.seek)
        self.tick.timeout.connect(self.advance)
        self.shortcut = QShortcut(
            QKeySequence("Space"), self.canvas, activated=self.toggle_timeline
        )
        self.seek(0)

        from .professional import setup_professional

        setup_professional(self)
        from . import clipboard_ui

        clipboard_ui.setup(self)
        from . import documents

        documents.install(self)
        from .recording_folders import backup_minutes

        self.version_timer = QTimer(self)
        self.version_timer.timeout.connect(self.backup_version)
        self.version_timer.start(backup_minutes(self.workspace) * 60_000)
        from . import tutorial

        from .ink import Drawing

        self.drawing = Drawing(self)
        from .voice_track import VoiceRanges

        self.voice_ranges = VoiceRanges(self, row)
        self.voice_ranges.refresh()
        tutorial.install(self)

    def backup_version(self):
        if not self.saved or not self.dirty:
            return
        try:
            db.automatic_version(self.root, self.data)
        except (OSError, ValueError) as exc:
            from .diagnostic_log import failure

            failure("Save automatic project version", exc)
            self.statusBar().showMessage("Could not save an automatic project version", 5000)

    def eventFilter(self, watched, event):
        if (
            event.type() == QEvent.KeyPress
            and watched is getattr(self, "tracks", None)
            and event.modifiers() == Qt.NoModifier
            and event.key() in (Qt.Key_Left, Qt.Key_Right)
        ):
            self.seek(self.t + (1 if event.key() == Qt.Key_Right else -1))
            return True
        if (
            event.type() == QEvent.NativeGesture
            and hasattr(self, "lanes")
            and watched is self.tracks.viewport()
            and self.lanes.gesture(event, watched)
        ):
            return True
        if (
            event.type() == QEvent.Wheel
            and hasattr(self, "lanes")
            and watched is self.tracks.viewport()
            and self.lanes.wheel(event)
        ):
            event.accept()
            return True
        if (
            event.type()
            in (
                QEvent.MouseButtonPress,
                QEvent.MouseButtonRelease,
                QEvent.MouseMove,
                QEvent.MouseButtonDblClick,
            )
            and hasattr(self, "lanes")
            and watched is self.tracks.viewport()
            and self.lanes.handle(event)
        ):
            return True
        return super().eventFilter(watched, event)

    def select(self, i):
        self.stop()
        super().select(i)
        if hasattr(self, "lanes"):
            self.lanes.drag = None
            self.lanes.magnify(1)
            self.narrator.sync()
        if hasattr(self, "slider"):
            self.seek(0)

    def redraw(self):
        super().redraw()
        self.seek(self.t)

    def seek(self, t, playing=False):
        if not playing:
            self.stop()
        self.t = max(0, min(self.s["frames"] - 1, t))
        self.slider.blockSignals(True)
        self.slider.setRange(0, self.s["frames"] - 1)
        self.slider.setValue(self.t)
        self.slider.blockSignals(False)
        if hasattr(self, "lanes"):
            self.lanes.ruler.update()
        self.clock.setText(
            f"{self.t} f   •   {self.t / 30:.2f} / {self.s['frames'] / 30:.2f} s"
        )
        if hasattr(self, "lanes"):
            start = self.lanes.scroll.value()
            if not start <= self.t < start + self.lanes.span():
                self.lanes.scroll.setValue(self.t)
        self.tracks.viewport().update()
        self.canvas.update()

    def stop(self):
        self.continuous = False
        self.playback_range = None
        self.tick.stop()
        for key in tuple(self.players):
            self.release_player(key)
        self.meters.clear()

    def release_player(self, key):
        player, _ = self.players.pop(key)
        player.stop()
        player.setAudioOutput(None)
        player.setSource(QUrl())
        player.deleteLater()
        self.meters.pop(key, None)

    def toggle_timeline(self):
        selection = self.voice_ranges.selected
        self.toggle(frame_range=selection[1:] if selection else None)

    def toggle(self, *, frame_range=None):
        if self.tick.isActive():
            return self.stop()
        if frame_range:
            self.seek(frame_range[0])
        elif self.t >= self.s["frames"] - 1:
            self.seek(0)
        self.playback_range = frame_range
        self.epoch = time.monotonic() - self.t / 30
        self.tick.start()
        self.advance()

    def advance(self):
        t = int((time.monotonic() - self.epoch) * 30)
        if self.playback_range:
            start, end = self.playback_range
            if t >= end:
                return self.seek(end - 1)
            t = max(start, t)
        if t >= self.s["frames"] and self.continuous and self.i + 1 < len(self.slides):
            self.nav.setCurrentRow(self.i + 1)
            self.continuous = True
            return self.toggle()
        if t >= self.s["frames"]:
            return self.seek(self.s["frames"] - 1)
        self.seek(t, True)
        active = {}
        for clip in self.layers:
            if not clip["start"] <= t < clip["start"] + clip["length"]:
                continue
            meta = self.data["assets"].get(clip["asset"], {})
            if editing.allowed(self.s, clip) and media.audible(clip, meta):
                active[clip["id"]] = (clip, meta)

        for key in self.players.keys() - active.keys():
            self.release_player(key)
        for key, (clip, meta) in active.items():
            volume = min(1, clip["gain"] / 100) * editing.envelope(clip, t - clip["start"])
            if key in self.players:
                self.players[key][1].setVolume(volume)
            else:
                self.start_player(clip, self.root / meta["path"], volume)

    def start_player(self, clip, path, volume):
        from .device_check import configure_output

        key = clip["id"]
        player = QMediaPlayer(self)
        output = QAudioOutput(player)
        configure_output(output, self.workspace)
        output.setVolume(volume)
        player.setAudioOutput(output)
        self.players[key] = (player, output)
        if hasattr(self, "mixer") and self.mixer.isVisible():
            from .mixer import observe

            observe(self, player, key)

        def play_loaded(status):
            if (
                status != QMediaPlayer.MediaStatus.LoadedMedia
                or self.players.get(key) != (player, output)
            ):
                return
            player.mediaStatusChanged.disconnect(play_loaded)
            frame = self.t - clip["start"]
            if not 0 <= frame < clip["length"]:
                return
            # Qt's FFmpeg backend ignores seeks made while the file is loading.
            position = round((frame + clip["offset"]) * 1000 / 30)
            if position and not player.isSeekable():
                self.statusBar().showMessage("This audio or video file cannot seek to the requested time.", 5000)
                return
            player.setPosition(position)
            player.play()

        player.mediaStatusChanged.connect(play_loaded)
        player.setSource(QUrl.fromLocalFile(str(path)))

    def split(self):
        clip = self.obj
        if not clip or clip["locked"]:
            return
        selection = self.voice_ranges.selected
        split_range = clip["kind"] == "Audio" and selection and selection[0] == self.index
        start = clip["start"]
        end = start + clip["length"]
        if split_range:
            _, first, last = selection
            if not max(start, first) < min(end, last):
                return self.error("Select a range that overlaps the audio clip.")
            cuts = [point for point in (first, last) if start < point < end]
            if not cuts:
                return self.error("At least one edge of the range must be inside the clip.")
        else:
            if not start < self.t < end:
                return self.error("Position the playhead inside the clip.")
            cuts = [self.t]
        if any(q["locked"] for q in editing.linked(self.layers, clip)):
            return self.error("Unlock linked clips before splitting.")

        self.stop()
        self.before()
        if split_range:
            kept = clip
            for point in cuts:
                right = self.layers[editing.cut_group(self.s, kept, point)]
                if point == first:
                    kept = right
        else:
            kept = self.layers[editing.cut_group(self.s, clip, cuts[0])]
        if self.index in self.voice_ranges.rows:
            self.voice_ranges.combined.setChecked(False)
        self.index = self.layers.index(kept)
        self.redraw()
        if self.tracks.isVisible():
            self.tracks.setFocus()

    def pick(self, index):
        super().pick(index)
        from .workspace import sync

        sync(self)
        if self.obj and self.obj.get("detached"):
            for field in ("gain", "mute"):
                self.fields[field].setEnabled(False)

    def detach_audio(self):
        o = self.obj
        if not o or o["kind"] != "Video" or o["locked"]:
            return self.error("Select an unlocked video in the timeline.")
        if o.get("detached"):
            return self.error("Audio has already been detached.")
        if not self.data["assets"][o["asset"]].get("audio"):
            return self.error("This video has no audio stream.")
        self.stop()
        self.before()
        sound = dict(o, id=uid(), kind="Audio", text="Sound • " + o["text"])
        o.update(detached=True, mute=True, solo=False)
        self.index += 1
        self.layers.insert(self.index, sound)
        self.redraw()

    def dragEnterEvent(self, event):
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [
            Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()
        ]
        if paths:
            event.acceptProposedAction()
            self.import_paths(paths)

    def add_media(self, new_slide=None):
        self.stop()
        names, _ = QFileDialog.getOpenFileNames(
            self,
            "Import video or audio",
            "",
            "Media (*.mp4 *.mov *.mkv *.webm *.avi *.m4v *.mp3 *.wav *.flac *.m4a *.ogg *.opus);;All files (*)",
        )
        if names:
            self.import_paths([Path(name) for name in names], new_slide)

    def import_paths(self, paths, new_slide=None):
        self.stop()
        if new_slide is None:
            choices = ["One new slide per file", "Current slide at playhead (overlay)"]
            choice, ok = QInputDialog.getItem(
                self, "Import media", "Destination", choices, 0, False
            )
            if not ok:
                return
            new_slide = choice == choices[0]
        errors = []
        for path in paths:
            try:
                self.attach(path, 0 if new_slide else self.t, new_slide=new_slide)
            except Exception as e:
                errors.append(f"{path.name} — {e}")
        if errors:
            self.error("\n".join(errors))

    def attach(self, path, start, camera=False, new_slide=False):
        if not path.is_file():
            raise ValueError("Choose a local media file.")
        meta = media.probe(path)
        if not (meta["width"] or meta["audio"]):
            raise ValueError("No playable streams.")
        staged = {"assets": {}}
        key = db.ingest(self.root, path, staged, meta)
        o = media.clip(meta, key, path.name, 0 if new_slide else start)
        if camera:
            o.update(x=1400, y=740, w=480, h=max(1, round(o["h"] * 480 / o["w"])))
        self.before()
        self.data["assets"].update(staged["assets"])
        if new_slide:
            self.i += 1
            self.slides.insert(
                self.i,
                dict(
                    slide(),
                    title=path.stem,
                    frames=o["length"],
                    layers=[o],
                    bg="#10151f",
                ),
            )
            self.refresh()
            return
        self.layers.append(o)
        self.s["frames"] = max(self.s["frames"], start + o["length"])
        for item in self.layers:
            if item.get("deck"):
                item["length"] = max(1, self.s["frames"] - item["start"])
        self.index = len(self.layers) - 1
        self.redraw()

    def reset(self, d, root, saved):
        if getattr(self, "empty_page", None) is not None:
            from .documents import show_document

            show_document(self)
        if hasattr(self, "decoder"):
            from .render import image

            self.stop()
            self.decoder.clear()
            self.peaks.clear()
            image.clear()
        if hasattr(self, "narrator"):
            self.narrator.select_project_voice(d)
        super().reset(d, root, saved)

    def allow_close_export(self, close_after_cancel=None):
        exports = getattr(self, "exports", None)
        if exports and exports.close_after_cancel is not None:
            return False
        if not getattr(self, "job", None) and not (exports and exports.waiting):
            return True
        if exports and exports.pause_started is not None:
            message = "An MP4 export is paused."
        elif getattr(self, "job", None):
            message = "An MP4 export is running."
        else:
            message = "MP4 exports are waiting in the queue."
        self.statusBar().showMessage(message)
        if close_after_cancel is not None and exports:
            warning = QMessageBox(QMessageBox.Information, "MP4 export in progress", message, parent=self)
            warning.setInformativeText("Closing will cancel this project’s unfinished exports.")
            cancel = warning.addButton("Cancel export and close", QMessageBox.DestructiveRole)
            open_queue = warning.addButton("Open export queue", QMessageBox.ActionRole)
            keep_open = warning.addButton("Keep open", QMessageBox.RejectRole)
            warning.setDefaultButton(keep_open)
            warning.setEscapeButton(keep_open)
            warning.exec()
            choice = warning.clickedButton()
            if choice is cancel:
                exports.cancel_and_close(close_after_cancel)
            elif choice is open_queue:
                exports.show()
                exports.raise_()
        return False

    def can_close_document(self):
        if not self.allow_close_export():
            return False
        if hasattr(self, "voice_ranges") and self.voice_ranges.mic.session:
            self.voice_ranges.mic.stop(False)
            return False
        editor = getattr(self.canvas, "editor", None)
        if editor is not None:
            editor.finish()
        self.stop()
        return True

    def closeEvent(self, e):
        if not self.allow_close_export(self.close if e.spontaneous() else None):
            e.ignore()
            return
        if e.spontaneous() and len(self.documents) == 1 and not self.dirty:
            choice = QMessageBox.question(
                self,
                "Close SlideStudio",
                "Are you sure you want to close SlideStudio?",
                QMessageBox.Yes | QMessageBox.Cancel,
                QMessageBox.Cancel,
            )
            if choice != QMessageBox.Yes:
                e.ignore()
                return
        if not self.can_close_document():
            e.ignore()
            return
        super().closeEvent(e)
        if e.isAccepted():
            from . import documents

            documents.closed(self)

    def publish(self):
        from .platform_support import FFMPEG_REQUIRED, LINUX

        if not LINUX and not shutil.which(media_tool("ffmpeg")):
            return self.error(FFMPEG_REQUIRED)
        self.stop()
        choice, ok = QInputDialog.getItem(
            self,
            "Export",
            "Slides",
            ["Entire lecture", "Current slide", "Range", "One MP4 per slide"],
            0,
            False,
        )
        if not ok:
            return
        a, b = 1, len(self.slides)
        if choice == "Current slide":
            a = b = self.i + 1
        elif choice == "Range":
            a, ok = QInputDialog.getInt(self, "Export", "First slide", 1, 1, b)
            if not ok:
                return
            b, ok = QInputDialog.getInt(self, "Export", "Last slide", b, a, b)
            if not ok:
                return
        from . import authoring

        height, ok = QInputDialog.getItem(
            self,
            "Export",
            "Resolution",
            authoring.HEIGHTS,
            authoring.HEIGHTS.index(authoring.export_height(self)),
            False,
        )
        if not ok:
            return
        authoring.export_height(self, height)
        d = dict(self.data, slides=self.slides[a - 1 : b])
        if choice == "Entire lecture":
            d["slides"] = [s for s in d["slides"] if not s.get("omit")]
            if not d["slides"]:
                return self.error("Include at least one slide in the full MP4.")
        from .production_ui import background, target

        suffix = {
            "Current slide": f" - Slide {a:02d}",
            "Range": f" - Slides {a:02d}-{b:02d}",
        }.get(choice, "")
        path = target(self, suffix=suffix, separate=choice == "One MP4 per slide")
        if path is not None:
            background(self, d, path, int(height))
