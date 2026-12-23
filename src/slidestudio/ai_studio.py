"""Local lecture production, review and course queue."""

from pathlib import Path
from PySide6.QtCore import QTimer, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QFileDialog,
    QLineEdit,
    QCheckBox,
    QPlainTextEdit,
    QTabWidget,
    QWidget,
    QSpinBox,
    QDoubleSpinBox,
    QMessageBox,
    QHeaderView,
)
from . import authoring, lecture, course, speech, production_ui, models, domain, natural, pocket_voice, expression
from .assistant_ui import run

from .welcome import prefs


def button(text, fn, primary=False):
    b = QPushButton(text)
    b.setAutoDefault(False)
    b.clicked.connect(lambda: fn())
    if primary:
        b.setObjectName("primary")
    return b


def title(text):
    b = QLabel(text)
    b.setObjectName("heading")
    return b


def line(layout, *widgets):
    row = QHBoxLayout()
    for x in widgets:
        if x is None:
            row.addStretch()
        else:
            row.addWidget(x)
    layout.addLayout(row)


def box(text, on=False):
    b = QCheckBox(text)
    b.setChecked(on)
    return b


class StudioDialog(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.results = []
        self.setWindowTitle("AI Studio • SlideStudio Professional 2.2.0")
        self.resize(1050, 710)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 18, 24, 18)
        outer.setSpacing(12)
        brand = QLabel("AI Studio")
        brand.setStyleSheet("font-size:26px;font-weight:bold")
        line(
            outer,
            brand,
            title("  /  LECTURE DIRECTOR"),
            None,
            button("Manage models", w.commands["Models"].trigger),
            button("Close", self.reject),
        )
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)

        def page(label):
            host = QWidget()
            self.tabs.addTab(host, label)
            l = QVBoxLayout(host)
            l.setContentsMargins(12, 16, 12, 12)
            l.setSpacing(12)
            return l

        queue = page("Course queue")
        voice = page("Voice && pronunciation")
        science = page("Scientific animation")
        line(
            queue,
            title("LECTURES"),
            None,
            button("Current project", lambda: self.add(None)),
            button("+ Add decks or projects", self.files),
            button("Remove", self.remove),
        )
        self.tree = QTreeWidget()
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(False)
        self.tree.setHeaderLabels(["Lecture", "Source", "Status"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.setColumnWidth(1, 180)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tree.setStyleSheet(
            "QTreeWidget::item {padding:8px} QHeaderView::section {padding:7px;background:#243759;color:white;border:0}"
        )
        queue.addWidget(self.tree, 1)
        self.output = QLineEdit(prefs().value("course_output", ""))
        self.output.setPlaceholderText("Choose a course folder for versioned outputs")
        line(queue, self.output, button("Browse…", self.browse))
        self.script = authoring.choice(
            ["Keep notes and draft blanks", "Redraft every slide in voice language"]
        )
        self.seconds = QSpinBox()
        self.seconds.setRange(10, 90)
        self.seconds.setValue(20)
        self.seconds.setSuffix(" s per draft")
        self.quality = authoring.choice(
            ["1080p MP4", "720p MP4", "Editable project only", "2160p MP4"]
        )
        self.quality.setCurrentText(authoring.export_height(w) + "p MP4")
        self.caps = authoring.choice(
            ["Timed script", "Whisper Tiny", "Whisper Small", "Off"]
        )
        self.voice = authoring.choice(lecture.voices)
        self.voice.setCurrentIndex(w.narrator.voice.currentIndex())
        self.focus = box("Match laser to speech", True)
        self.reuse = box("Reuse unchanged slides", True)
        self.editable = box("Simplified editable PPTX")
        self.guidance = QLineEdit()
        self.guidance.setPlaceholderText(
            "Optional guidance for Qwen, e.g. explain every symbol"
        )
        self.guidance.setMaxLength(400)
        line(
            queue,
            title("PRODUCTION SETTINGS"),
            None,
            button("Draft & review open project", lambda: authoring.write(w)),
        )
        line(
            queue,
            QLabel("Narrator"),
            self.voice,
            QLabel("Subtitles"),
            self.caps,
            QLabel("Output"),
            self.quality,
        )
        line(queue, self.script, self.seconds, self.guidance)
        line(queue, self.focus, self.reuse, self.editable, None)
        self.zoom = box("Smart zoom and pan")
        self.zoom.toggled.connect(
            lambda on: self.focus.setChecked(True) if on else None
        )
        self.focus.toggled.connect(
            lambda on: self.zoom.setChecked(False) if not on else None
        )
        self.moodle = box("Include Moodle SCORM and transcript")
        self.moodle.setToolTip(
            "Generate lecture.mp4, timed captions, chapters, transcript and a separate student SCORM package."
        )
        line(queue, self.zoom, self.moodle, None)
        self.summary = QLabel()
        self.summary.setTextFormat(Qt.PlainText)
        self.caps.currentIndexChanged.connect(
            lambda i: self.summary.setText(
                "Check Whisper transcripts for numbers, units and technical terms."
                if i in (1, 2)
                else "Review generated scripts before publishing."
            )
        )
        self.summary.setWordWrap(True)
        queue.addWidget(self.summary)
        self.show_result = button("Open selected result", self.open_result)
        self.show_result.setEnabled(False)
        self.build_button = button("Generate lecture", self.build, True)
        line(
            queue,
            button("Open output folder", self.folder),
            self.show_result,
            None,
            self.build_button,
        )
        self.add(None)
        line(voice, title("NARRATOR"), None, button("Preview voice", self.preview))
        self.narrator = authoring.choice(lecture.voices)
        self.narrator.setCurrentIndex(self.voice.currentIndex())
        self.narrator.currentIndexChanged.connect(self.voice.setCurrentIndex)
        self.voice.currentIndexChanged.connect(self.narrator.setCurrentIndex)
        self.speed = QDoubleSpinBox()
        self.speed.setRange(0.6, 1.6)
        self.speed.setSingleStep(0.05)
        self.speed.setValue(w.data.get("speech", {}).get("speed", 1))
        self.speed.setSuffix(" ×")
        self.pauses = authoring.pause_controls(w.data.get("speech", {}))
        line(
            voice,
            *(
                item
                for field in self.pauses.values()
                for item in (QLabel(field.accessibleName()), field)
            ),
            None,
        )
        line(
            voice,
            self.narrator,
            QLabel("Speaking rate"),
            self.speed,
            None,
            button("Apply voice settings to editor", self.apply),
        )
        line(
            voice,
            QLabel(
                "Script cues   •   **emphasis** slows and boosts a phrase.   [pause 0.6] adds silence.   [think] and [ask] give students time."
            ),
            None,
            button("Retake sentence", lambda: production_ui.retake(w)),
        )
        self.teaching, self.frequency = authoring.teaching_controls(
            w.data.get("speech", {})
        )
        line(
            voice,
            QLabel("Teaching style"),
            self.teaching,
            self.frequency,
            button(
                "Edit opening…",
                lambda: authoring.edit_opening(
                    w, self.teaching.currentText(), self.voice.currentText().split()[-1]
                ),
            ),
            None,
        )
        self.narration_style = authoring.narration_style(w.data.get("speech", {}))
        self.pace = authoring.reading_pace(
            w.data.get("speech", {}),
            [self.speed, self.pauses["paragraph_pause"], self.pauses["point_pause"]],
        )
        line(
            voice,
            QLabel("Question pause style (English)"),
            self.narration_style,
            QLabel("Reading pace"),
            self.pace,
            None,
        )
        self.expression = authoring.pitch(w.data.get("speech", {}))
        line(voice, QLabel("Pitch"), self.expression, None)
        self.extra = authoring.choice(["No additional edition"] + lecture.voices)
        line(voice, QLabel("Additional language edition"), self.extra, None)
        note = QLabel(
            "A second language gets a separate project and new scripts based on the slides. The primary edition keeps notes unless you select Redraft. Check technical terms before publishing."
        )
        note.setWordWrap(True)
        voice.addWidget(note)
        line(
            voice,
            title("PRONUNCIATION DICTIONARY"),
            None,
            button("Add neuroscience terms", self.starter),
            button("Import…", self.read_terms),
            button("Save as…", self.save_terms),
        )
        self.terms = QPlainTextEdit(w.data.get("speech", {}).get("terms", ""))
        self.terms.setPlaceholderText("EEG = E E G\nHz = hertz")
        voice.addWidget(self.terms, 1)
        voice.addWidget(
            QLabel(
                "One term = pronunciation per line. Case matters. The dictionary applies to both editions."
            )
        )
        science.addWidget(title("ANIMATED SIGNALS   /   MINILM"))
        science.addWidget(
            QLabel(
                "Describe the signal. MiniLM selects a mathematical template and inserts a new editable slide."
            )
        )
        self.prompt = QLineEdit("A damped oscillation with exponential decay")
        science.addWidget(self.prompt)
        line(
            science,
            *[
                button(x, lambda t=x: self.prompt.setText(t))
                for x in [
                    "Periodic sine wave",
                    "Damped oscillation",
                    "Superposition of two frequencies",
                ]
            ],
            None,
        )
        self.signal = authoring.choice(
            [
                "Automatic • MiniLM",
                "Periodic signal",
                "Damped oscillation",
                "Superposition",
                "Chirp",
                "Amplitude modulation",
                "Gaussian pulse",
                "Square wave",
                "Exponential decay",
                "Logistic growth",
                "EEG alpha burst",
                "Event-related potential",
                "Frequency response",
            ]
        )
        line(science, QLabel("Signal template"), self.signal, None)
        self.duration = QSpinBox()
        self.duration.setRange(2, 60)
        self.duration.setValue(6)
        self.duration.setSuffix(" seconds")
        line(
            science,
            QLabel("Slide duration"),
            self.duration,
            None,
            button("Insert animation", self.diagram, True),
        )
        science.addWidget(
            QLabel(
                "The curve draws over the first four seconds or the available slide duration. These are illustrative signals."
            )
        )
        science.addStretch()
        line(
            outer,
            title("ON THIS COMPUTER"),
            QLabel(
                "   •   ".join(k for k in (pocket_voice.NAME, *models.GROUPS) if models.available(k))
                or "Install models before producing lectures"
            ),
            None,
        )

    def showEvent(self, event):
        super().showEvent(event)
        # Selecting a row during construction can enter Qt's tree layout before
        # the dialog and header are ready.
        QTimer.singleShot(0, self.tree, self.select_first_lecture)

    def select_first_lecture(self):
        if self.tree.isVisible() and self.tree.currentItem() is None:
            item = self.tree.topLevelItem(0)
            if item is not None:
                self.tree.setCurrentItem(item)

    def add(self, path):
        if any(
            self.tree.topLevelItem(i).data(0, Qt.UserRole) == path
            for i in range(self.tree.topLevelItemCount())
        ):
            return
        name = (
            self.w.data.get("title")
            if path is None
            else (
                Path(path).parent.name
                if Path(path).name == "manifest.json"
                else Path(path).stem
            )
        )
        item = QTreeWidgetItem(
            [
                name or "Untitled",
                "Open editor" if path is None else Path(path).suffix[1:].upper(),
                "Ready",
            ],
        )
        item.setData(0, Qt.UserRole, path)
        item.setToolTip(0, path or "Uses the current unsaved edits")
        self.tree.addTopLevelItem(item)
        if self.tree.isVisible():
            self.tree.setCurrentItem(item)
        self.summary.setText(
            "Each edition gets a new folder. Review generated scripts and captions before sharing."
        )

    def files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Add lectures",
            "",
            "Decks and projects (*.ppt *.pptx *.pdf *.PPT *.PPTX *.PDF manifest.json)",
        )
        if (
            paths
            and self.tree.topLevelItemCount() == 1
            and self.tree.topLevelItem(0).data(0, Qt.UserRole) is None
            and not self.w.dirty
            and not self.w.saved
        ):
            self.tree.takeTopLevelItem(0)
        for path in paths:
            self.add(path)

    def remove(self):
        if self.tree.currentItem():
            self.tree.takeTopLevelItem(
                self.tree.indexOfTopLevelItem(self.tree.currentItem())
            )

    def browse(self):
        dest = QFileDialog.getExistingDirectory(
            self, "Course output", self.output.text()
        )
        if dest:
            self.output.setText(dest)

    def folder(self):
        if self.output.text() and Path(self.output.text()).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.output.text()))
        else:
            self.browse()

    def open_result(self):
        item = self.tree.currentItem()
        paths = item.data(0, Qt.UserRole + 1) if item else None
        if not paths:
            return self.warn("Select a completed lecture.")
        target = paths[0]
        if len(paths) > 1:
            from PySide6.QtWidgets import QInputDialog

            target, ok = QInputDialog.getItem(
                self, "Edition", "Choose the edition", paths, 0, False
            )
            if not ok:
                return
        self.accept()
        self.w.open_path(Path(target) / "manifest.json")

    def warn(self, msg):
        QMessageBox.warning(self, "AI Studio", str(msg))

    def starter(self):
        try:
            current = speech.glossary(self.terms.toPlainText())
        except ValueError as exc:
            return self.warn(exc)
        for k, v in speech.glossary(course.TERMS).items():
            if k not in current:
                self.terms.appendPlainText(k + " = " + v)

    def read_terms(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Load pronunciation dictionary", "", "Text (*.txt)"
        )
        if path:
            try:
                text = Path(path).read_text()
                speech.glossary(text)
                self.terms.setPlainText(text)
            except (ValueError, OSError) as exc:
                self.warn(exc)

    def save_terms(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save dictionary", "pronunciations.txt", "Text (*.txt)"
        )
        if path:
            try:
                Path(path).write_text(self.settings()["terms"])
            except (OSError, ValueError) as exc:
                self.warn(exc)

    def settings(self):
        text = self.terms.toPlainText()
        speech.glossary(text)
        return dict(
            terms=text,
            speed=self.speed.value(),
            style=self.narration_style.currentText(),
            teaching=self.teaching.currentText(),
            frequency=self.frequency.currentText(),
            **{key: b.value() for key, b in self.pauses.items()},
            **natural.setting(self.pace.currentText()),
            **expression.setting(self.expression.currentText()),
        )

    def apply(self):
        try:
            settings = self.settings()
        except ValueError as exc:
            return self.warn(exc)
        self.w.before()
        self.w.data["speech"] = settings
        self.w.narrator.voice.setCurrentIndex(self.voice.currentIndex())
        self.w.refresh()

    def preview(self):
        try:
            production_ui.preview(
                self.w, self.voice.currentText().split()[-1], self.settings()
            )
        except ValueError as exc:
            self.warn(exc)

    def diagram(self):
        if not self.signal.currentIndex() and not self.prompt.text().strip():
            return self.warn("Enter a description.")
        w = self.w
        frames = self.duration.value() * 30

        def done(result, _):
            label, layers = result
            w.before()
            w.i += 1
            w.slides.insert(
                w.i,
                dict(
                    domain.slide(),
                    title=label,
                    bg="#102344",
                    frames=frames,
                    layers=layers,
                ),
            )
            w.refresh()
            self.accept()

        if self.signal.currentIndex():
            done(course.diagram(self.signal.currentText(), frames), None)
        else:
            run(w, dict(mode="diagram", prompt=self.prompt.text(), frames=frames), done)

    def build(self):
        if getattr(self.w, "job", None):
            return self.warn("Finish the active export before generating a lecture.")
        if not self.output.text():
            self.browse()
        if not self.output.text():
            return
        dest = Path(self.output.text()).expanduser().resolve()
        if not dest.is_dir():
            return self.warn("Choose a course output folder.")
        try:
            settings = self.settings()
        except ValueError as exc:
            return self.warn(exc)
        rows = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        if not rows:
            return self.warn("Add a project or deck first.")
        sources = []
        for item in rows:
            path = item.data(0, Qt.UserRole)
            sources.append(
                dict(path=path)
                if path
                else dict(path=str(self.w.root / "manifest.json"), data=self.w.data)
            )
        voices = [self.voice.currentText().split()[-1]]
        if self.extra.currentIndex():
            second = self.extra.currentText().split()[-1]
            if course.LANG[second[0]] == course.LANG[voices[0][0]]:
                return self.warn("Use a different language for the second edition.")
            voices.append(second)
        if self.moodle.isChecked() and (
            self.caps.currentIndex() == 3 or self.quality.currentIndex() == 2
        ):
            return self.warn("Choose video and captions for Moodle delivery.")
        required = list(dict.fromkeys(models.voice_model(v) for v in voices))
        if self.focus.isChecked():
            required.append("MiniLM")
        if self.caps.currentIndex() in (1, 2):
            required.append(self.caps.currentText())
        if (
            len(voices) > 1
            or self.script.currentIndex()
            or any(
                source["path"].lower().endswith(".pdf")
                or (
                    "data" in source
                    and any(
                        not s.get("notes", "").strip() for s in source["data"]["slides"]
                    )
                )
                for source in sources
            )
        ):
            required.append("Qwen3 VL")
        missing = [name for name in required if not models.available(name)]
        if missing:
            return self.warn(
                "Install these components in Manage models first • "
                + ", ".join(missing)
            )
        prefs().setValue("course_output", str(dest))
        if self.quality.currentIndex() != 2:
            authoring.export_height(self.w, self.quality.currentText().partition("p")[0])
        request = dict(
            mode="course",
            zoom=self.zoom.isChecked(),
            moodle=self.moodle.isChecked(),
            sources=sources,
            output=str(dest),
            voices=voices,
            speech_settings=settings,
            captions=["script", "whisper", "small", "off"][self.caps.currentIndex()],
            height=[1080, 720, 1080, 2160][self.quality.currentIndex()],
            movie=self.quality.currentIndex() != 2,
            editable=self.editable.isChecked(),
            reuse=self.reuse.isChecked(),
            seconds=self.seconds.value(),
            focus=self.focus.isChecked(),
            redraft=bool(self.script.currentIndex()),
            guidance=self.guidance.text(),
        )

        def done(results, folder):
            self.results = results
            errors = []
            for i, item in enumerate(rows):
                batch = results[i * len(voices) : (i + 1) * len(voices)]
                paths = [r["path"] for r in batch if "error" not in r]
                errors.extend(r["error"] for r in batch if "error" in r)
                item.setData(0, Qt.UserRole + 1, paths)
                item.setText(
                    2,
                    f"{len(paths)}/{len(batch)} done   ·   {sum(len(r.get('reused', [])) for r in batch)} reused",
                )
                item.setToolTip(2, "\n".join(r.get("error", r["path"]) for r in batch))
            self.show_result.setEnabled(len(errors) < len(results))
            self.summary.setText(
                f"{len(results) - len(errors)} of {len(results)} editions completed. "
                + (
                    errors[0][:160]
                    if errors
                    else "Review Whisper captions for units and names."
                    if self.caps.currentIndex() in (1, 2)
                    else "Select a lecture to open its editable version."
                )
            )

        self.summary.setText(
            "Production stopped before completion. Completed folders are preserved."
        )
        run(self.w, request, done)


def show(w):
    if getattr(w, "job", None):
        return w.error("Finish or cancel export first.")
    w.stop()
    d = StudioDialog(w)
    d.exec()
    d.deleteLater()
