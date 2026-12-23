"""Review local drafts before making a single undoable project edit."""

from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QPushButton,
    QDialogButtonBox,
    QFormLayout,
    QComboBox,
    QCheckBox,
    QSpinBox,
    QDoubleSpinBox,
    QPlainTextEdit,
    QLineEdit,
    QLabel,
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QStackedWidget,
)
from . import expression, natural, teaching_narration
from .assistant_ui import run
from .render import paint
from .speech import glossary


HEIGHTS = ["720", "1080", "2160"]


def export_height(w, value=None):
    """The MP4 height used last time, 720 at first. Pass a value to remember it."""
    if value is not None:
        w.workspace.setValue("export/height", str(value))
    saved = str(w.workspace.value("export/height", "720"))
    return saved if saved in HEIGHTS else "720"


def choice(items):
    box = QComboBox()
    box.addItems(items)
    return box


def form(w, title):
    dialog = QDialog(w)
    dialog.setWindowTitle(title)
    dialog.setMinimumWidth(460)
    return dialog, QFormLayout(dialog)


def buttons(d, label):
    row = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    row.button(QDialogButtonBox.Ok).setText(label)
    row.accepted.connect(d.accept)
    row.rejected.connect(d.reject)
    return row


def snapshot(w, s, path):
    image = QImage(960, 540, QImage.Format_RGB32)
    layers = [
        dict(o, reveals=[], start=0, fade_in=0, fade_out=0, motion="")
        for o in s["layers"]
        if not o["hidden"]
        and not o.get("caption")
        and not o.get("auto")
        and o["kind"] not in ("Video", "Audio")
    ]
    with QPainter(image) as p:
        p.scale(0.5, 0.5)
        paint(p, dict(s, layers=layers, dip=0), w.data, w.root, 0)
    if not image.save(str(path)):
        raise OSError("Could not save slide preview")
    text = [o["text"] for o in layers if o["kind"] == "Text"]
    if any(o.get("deck") and o["kind"] == "Image" for o in layers):
        text.insert(0, s.get("source_text", ""))
    return dict(image=str(path), title=s["title"], text="\n".join(text))


class Review(QDialog):
    def __init__(self, w, targets, pages, drafts, *, plan=None):
        super().__init__(w)
        self.setWindowTitle("Review lecture scripts")
        self.resize(980, 620)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Check facts, equations and names against the slide. Only checked scripts will be applied."
            )
        )
        body = QHBoxLayout()
        layout.addLayout(body, 1)
        self.list = QTreeWidget()
        self.list.setHeaderLabel("Include in lecture")
        self.list.setRootIsDecorated(False)
        self.list.setMaximumWidth(225)
        body.addWidget(self.list)
        stack = QStackedWidget()
        body.addWidget(stack, 1)
        self.rows = []
        pictures = []
        for (n, s), page, text in zip(targets, pages, drafts, strict=True):
            item = QTreeWidgetItem(self.list, [f"{n + 1}   {s['title']}"])
            item.setCheckState(
                0, Qt.Unchecked if s.get("notes", "").strip() else Qt.Checked
            )
            panel = QWidget()
            col = QVBoxLayout(panel)
            pic = QLabel()
            pic.setAlignment(Qt.AlignCenter)
            pictures.append(pic)
            col.addWidget(pic)
            col.addWidget(QLabel("Current speaker notes"))
            old = QPlainTextEdit(s.get("notes", ""))
            old.setReadOnly(True)
            old.setMaximumHeight(68)
            col.addWidget(old)
            edit = QPlainTextEdit(text)
            edit.setAccessibleName("Editable draft")
            if plan is None:
                col.addWidget(QLabel("Editable draft"))
                col.addWidget(edit, 1)
            else:
                row = QHBoxLayout()
                for label, field in (
                    ("Teaching plan", QPlainTextEdit(plan)),
                    ("Editable narration", edit),
                ):
                    if field is not edit:
                        field.setReadOnly(True)
                    field.setAccessibleName(label)
                    column = QVBoxLayout()
                    column.addWidget(QLabel(label))
                    column.addWidget(field)
                    row.addLayout(column, 1)
                col.addLayout(row, 1)
            stack.addWidget(panel)
            self.rows.append((item, s, edit))

        def select(item, previous):
            if previous is not None:
                pictures[self.list.indexOfTopLevelItem(previous)].clear()
            if item is None:
                return
            i = self.list.indexOfTopLevelItem(item)
            pictures[i].setPixmap(
                QPixmap.fromImage(
                    QImage(pages[i]["image"]).scaledToWidth(
                        512, Qt.SmoothTransformation
                    )
                )
            )
            stack.setCurrentIndex(i)

        self.list.currentItemChanged.connect(select)
        self.list.setCurrentItem(self.rows[0][0])
        layout.addWidget(buttons(self, "Apply checked scripts"))

    def apply(self, w):
        edits = [
            (s, e.toPlainText().strip())
            for item, s, e in self.rows
            if item.checkState(0) == Qt.Checked
            and e.toPlainText().strip()
            and e.toPlainText().strip() != s.get("notes", "")
        ]
        if edits:
            w.before()
            for s, text in edits:
                s["previous_notes"] = s.get("notes", "")
                s["notes"] = text
            w.refresh()
            w.inspector.setCurrentIndex(0)


def restore(w):
    if "previous_notes" not in w.s:
        return w.error("No previous draft saved for this slide.")
    w.before()
    w.s["notes"], w.s["previous_notes"] = w.s["previous_notes"], w.s.get("notes", "")
    w.refresh()


def teaching_draft(w, target, page, options):
    """Review and edit the plan before using it to draft narration."""
    index, slide = target
    page.update(
        notes=slide.get("notes", ""),
        previous_title=w.slides[index - 1]["title"] if index else "",
        next_title=w.slides[index + 1]["title"] if index + 1 < len(w.slides) else "",
    )

    def review_plan(plans, _):
        dialog, layout = form(w, "Review teaching plan")
        dialog.resize(650, 480)
        layout.addRow(QLabel("Edit the teaching plan before drafting the narration."))
        plan, recommended = teaching_narration.split_plan(plans[0])
        field = QPlainTextEdit(plan)
        field.setAccessibleName("Editable teaching plan")
        layout.addRow(field)
        duration = duration_field()
        duration.setValue(recommended)
        layout.addRow("Target duration", duration)
        actions = buttons(dialog, "Draft narration")
        layout.addRow(actions)
        apply_button = actions.button(QDialogButtonBox.Ok)

        def sync():
            apply_button.setEnabled(bool(field.toPlainText().strip()))

        field.textChanged.connect(sync)
        sync()
        accepted = dialog.exec()
        plan = field.toPlainText().strip()
        seconds = duration.value()
        dialog.deleteLater()
        if not accepted or not plan:
            return

        def review_script(drafts, _):
            review = Review(w, [target], [page], drafts, plan=plan)
            if review.exec():
                review.apply(w)
            review.deleteLater()

        run(
            w,
            dict(options, task="Teaching narration", plan=plan, seconds=seconds),
            review_script,
        )

    run(w, dict(options, task="Teaching plan"), review_plan)


def duration_field():
    seconds = QSpinBox()
    seconds.setRange(teaching_narration.MIN_SECONDS, teaching_narration.MAX_SECONDS)
    seconds.setValue(teaching_narration.DEFAULT_SECONDS)
    seconds.setSuffix(" seconds")
    seconds.setAccessibleName("Target duration")
    return seconds


def write(w):
    d, f = form(w, "Draft lecture scripts  •  Qwen3 VL")
    scope = choice(["Current slide", "Slides without notes", "All slides"])
    audience = choice(
        ["Undergraduate students", "Beginners", "Graduate students", "Domain experts"]
    )
    lang = choice(["English", "Spanish", "French", "Italian", "Brazilian Portuguese"])
    seconds = duration_field()
    seconds.setSuffix(" seconds per slide")
    guide = QLineEdit()
    guide.setMaxLength(400)
    guide.setPlaceholderText("e.g. Explain each variable before the formula")
    teaching = QCheckBox("Plan the explanation before writing the narration")
    teaching.setToolTip("Build intuition, identify key terms, and review an optional example for the current slide.")

    def teaching_scope(enabled):
        if enabled:
            scope.setCurrentIndex(0)
        scope.setEnabled(not enabled)
        seconds.setVisible(not enabled)
        automatic.setVisible(enabled)

    automatic = QLabel("Estimated from the slide")
    automatic.hide()
    target = QWidget()
    target_layout = QHBoxLayout(target)
    target_layout.setContentsMargins(0, 0, 0, 0)
    target_layout.addWidget(seconds)
    target_layout.addWidget(automatic)
    teaching.toggled.connect(teaching_scope)
    for label, widget in zip(
        ["Slides", "Audience", "Language", "Target", "Guidance"],
        [scope, audience, lang, target, guide],
    ):
        f.addRow(label, widget)
    f.addRow("Teaching Narration", teaching)
    f.addRow(QLabel("Uses static slide images and text. Review before applying."))
    f.addRow(buttons(d, "Generate locally"))
    if not d.exec():
        return
    targets = [
        (i, s)
        for i, s in enumerate(w.slides)
        if (s is w.s, not s.get("notes", "").strip(), True)[scope.currentIndex()]
    ]
    if not targets:
        return w.error("All slides already have notes.")
    with TemporaryDirectory() as tmp:
        pages = [snapshot(w, s, Path(tmp) / f"{i}.png") for i, s in targets]

        options = dict(
            mode="draft",
            pages=pages,
            audience=audience.currentText(),
            language=lang.currentText(),
            seconds=seconds.value(),
            guidance=guide.text(),
        )
        if teaching.isChecked():
            teaching_draft(w, targets[0], pages[0], options)
            return

        def review(drafts, _):
            dialog = Review(w, targets, pages, drafts)
            if dialog.exec():
                dialog.apply(w)
            dialog.deleteLater()

        run(w, options, review)


def pause_controls(settings):
    from .speech import PAUSES

    controls = {}
    for name, key in [
        ("Between slides", "slide_pause"),
        ("Between paragraphs", "paragraph_pause"),
        ("Between points", "point_pause"),
        ("At [think]", "key_pause"),
        ("At [ask]", "ask_pause"),
    ]:
        field = QDoubleSpinBox()
        field.setRange(0, 10)
        field.setSingleStep(0.05)
        field.setValue(settings.get(key, PAUSES[key]))
        field.setSuffix(" s")
        field.setAccessibleName(name)
        controls[key] = field
    return controls


def teaching_controls(current):
    from .delivery import STYLES, FREQUENCIES

    style = choice(list(STYLES))
    style.setCurrentText(current.get("teaching", "Professional"))
    style.setAccessibleName("Teaching style")
    style.setToolTip(
        "Add a short English opening without changing notes. Professional follows your script."
    )
    frequency = choice(list(FREQUENCIES))
    frequency.setCurrentText(current.get("frequency", "Occasional"))
    frequency.setAccessibleName("Opening frequency")
    frequency.setToolTip(
        "Occasional uses every second slide. Sparse uses every third slide. Both start on slide one."
    )
    return style, frequency


def edit_opening(w, style, voice):
    from . import delivery
    from PySide6.QtWidgets import QMessageBox

    if style == "Professional" or not voice.startswith(("a", "b")):
        QMessageBox.information(
            w,
            "Teaching opening",
            "Choose an English voice and a teaching style other than Professional.",
        )
        return
    slide = w.s
    script = slide.get("notes", "")
    d, form_layout = form(w, f"{style} • Teaching opening")
    d.resize(700, 430)
    current = slide.get("teaching_openings", {})
    suggested = delivery.opening(script, dict(teaching=style), voice, w.i)
    field = QPlainTextEdit(current.get(style, suggested.partition(" [pause ")[0]))
    field.setPlaceholderText("Leave blank to skip the opening on this slide.")
    form_layout.addRow("Opening", field)
    notes = QPlainTextEdit(script)
    notes.setReadOnly(True)
    form_layout.addRow("Original notes", notes)
    label = QLabel(
        "Review the opening before saving. Notes remain unchanged. Apply the selected style to hear it."
    )
    label.setWordWrap(True)
    form_layout.addRow(label)
    ask = QPushButton("Suggest with local Qwen3 VL")
    ask.setAutoDefault(False)

    def suggest():
        with TemporaryDirectory() as tmp:
            page = snapshot(w, slide, Path(tmp) / "slide.png")
            page["notes"] = script
            run(
                w,
                dict(
                    mode="draft",
                    task="Teaching opening",
                    pages=[page],
                    audience="university students",
                    language="English",
                    seconds=8,
                    guidance=style,
                ),
                lambda drafts, _: field.setPlainText(drafts[0].strip()),
            )

    ask.clicked.connect(suggest)
    form_layout.addRow(ask)
    controls = buttons(d, "Save opening")
    reset = controls.addButton("Use automatic", QDialogButtonBox.ResetRole)
    reset.clicked.connect(lambda: d.done(2))
    form_layout.addRow(controls)
    while True:
        result = d.exec()
        if not result:
            return
        updated = dict(current)
        if result == 2:
            updated.pop(style, None)
        else:
            value = " ".join(field.toPlainText().split())
            if delivery.HESITATION.search(value) or len(value) > 240 or "[" in value:
                label.setText(
                    "Use at most 240 characters without hesitation sounds or pause tags."
                )
                continue
            updated[style] = value
        w.before()
        slide["teaching_openings"] = updated
        w.refresh()
        return


def narration_style(current):
    from .speech import STYLES

    box = choice(list(STYLES))
    box.setCurrentText(current.get("style", "Professional"))
    box.setToolTip(
        "English narration adds only silence after the first question. Written pauses take priority."
    )
    return box


def pitch(current):
    box = choice([expression.STANDARD, expression.LIVELIER])
    box.setCurrentText(current.get("expression", expression.STANDARD))
    box.setAccessibleName("Pitch")
    box.setToolTip(
        "Livelier widens the rise and fall of the voice so long lectures sound less monotonous. The timing stays the same."
        + ("" if expression.available() else " Reinstall Kokoro in Models to add it.")
    )
    return box


def reading_pace(current, fields):
    """The Reading pace list. A natural pace sets the rate and these pauses itself, so their fields rest."""
    box = choice([natural.MANUAL, *natural.PACES])
    box.setCurrentText(current.get("pacing", natural.MANUAL))
    box.setAccessibleName("Reading pace")
    box.setToolTip(
        "Natural reads like a person: about 155 words a minute, with a pause after every sentence. "
        "Calm and slow leave more room. Manual uses the speaking rate and pauses you set."
    )

    def sync():
        for field in fields:
            field.setEnabled(box.currentText() == natural.MANUAL)

    box.currentIndexChanged.connect(sync)
    sync()
    return box


def settings(w):
    d, f = form(w, "Narrator studio  •  Project voice settings")
    current = w.data.get("speech", {})
    speed = QDoubleSpinBox()
    speed.setRange(0.6, 1.6)
    speed.setSingleStep(0.05)
    speed.setValue(current.get("speed", 1))
    speed.setSuffix(" ×")
    terms = QPlainTextEdit(current.get("terms", ""))
    terms.setPlaceholderText("EEG = E E G\nBCI = B C I\nHz = hertz")
    teaching, frequency = teaching_controls(current)
    f.addRow("Teaching style (English)", teaching)
    f.addRow("Opening frequency", frequency)
    style = narration_style(current)
    f.addRow("Question pause style (English)", style)
    pauses = pause_controls(current)
    pace = reading_pace(current, [speed, pauses["paragraph_pause"], pauses["point_pause"]])
    f.addRow("Reading pace", pace)
    lively = pitch(current)
    f.addRow("Pitch", lively)
    f.addRow("Speaking rate", speed)
    for field in pauses.values():
        f.addRow(field.accessibleName(), field)
    f.addRow("Pronunciations", terms)
    f.addRow(
        QLabel(
            "Use one term = pronunciation per line. Case matters.\nInsert [pause 0.8] in a script for 0.8 seconds of silence.\nType [think] after a key idea and [ask] after a question to the class.\nRegenerate narration to hear changes."
        )
    )
    f.addRow(buttons(d, "Save voice settings"))
    while d.exec():
        try:
            glossary(terms.toPlainText())
        except ValueError as e:
            w.error(str(e))
            continue
        w.before()
        w.data["speech"] = dict(
            speed=speed.value(),
            terms=terms.toPlainText(),
            style=style.currentText(),
            teaching=teaching.currentText(),
            frequency=frequency.currentText(),
            **{key: b.value() for key, b in pauses.items()},
            **natural.setting(pace.currentText()),
            **expression.setting(lively.currentText()),
        )
        w.refresh()
        break
