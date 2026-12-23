"""Lecture production commands and nonblocking MP4 rendering."""

import re
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtWidgets import (
    QPushButton,
    QFileDialog,
    QCheckBox,
    QLabel,
    QDialog,
    QVBoxLayout,
    QListWidget,
    QInputDialog,
    QLineEdit,
    QSpinBox,
)
from . import (
    script_editor,
    production as prod,
    publishing,
    lecture,
    models,
    authoring,
    persistence as db,
)
from .assistant_ui import run


def background(w, data, path, height):
    from .queue_ui import queue

    queue(w).add(data, path, height)


def available_destination(folder, stem, extension, reserved):
    for number in count(1):
        name = stem if number == 1 else f"{stem} ({number})"
        path = folder / (name + extension)
        if not path.exists() and not path.is_symlink() and path.resolve() not in reserved:
            return path


def target(w, *, suffix="", separate=False):
    from .recording_folders import project_directory

    exports = getattr(w, "exports", None)
    reserved = {item[1].resolve() for item in exports.jobs()} if exports else set()
    title = w.root.name if w.saved else w.data["title"]
    clean_title = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", title)
    stem = " ".join(clean_title.split()).strip(" .")[:80].rstrip(" .")
    stem = (stem or "Lecture") + suffix
    try:
        folder = w.root if w.saved else project_directory(getattr(w, "workspace", None))
        if separate:
            parent = QFileDialog.getExistingDirectory(
                w, "Choose where to create the slide videos folder", str(folder)
            )
            if not parent:
                return None
            destination = available_destination(Path(parent), stem + " - Slides", "", reserved)
            destination.mkdir()
            return destination

        suggested = available_destination(folder, stem, ".mp4", reserved)
        name = QFileDialog.getSaveFileName(w, "Export MP4", str(suggested), "Video (*.mp4)")[0]
        if not name:
            return None
        path = Path(name).with_suffix(".mp4")
        if path.exists() or path.is_symlink() or path.resolve() in reserved:
            raise ValueError("Choose a new filename.")
        return path
    except (OSError, ValueError) as error:
        w.error(error)
        return None


def render(
    w,
    slides,
    voice,
    focus,
    captions,
    reveal,
    seconds=30,
    path=None,
    height=720,
    retake=None,
):
    from .professional import Manager

    needed = [models.voice_model(voice)]
    if focus:
        needed.append("MiniLM")
    if any(not s.get("notes", "").strip() for s in slides):
        needed.append("Qwen3 VL")
    missing = [n for n in needed if not models.available(n)]
    if missing:
        manager = Manager(w)
        manager.log.setPlainText(
            "Install these components to continue • " + ", ".join(missing)
        )
        manager.exec()
        if not all(models.available(n) for n in needed):
            return
    w.stop()
    with TemporaryDirectory() as tmp:
        pages = []
        for n, s in enumerate(slides):
            from .delivery import context

            page = dict(
                script=s.get("notes", ""),
                anchors=prod.regions(s),
                targets=s.get("pointer_targets"),
                **context(w.data, s),
            )
            if not page["script"].strip():
                page.update(authoring.snapshot(w, s, Path(tmp) / f"{n}.png"))
            if retake:
                page.update(retake)
            pages.append(page)

        def done(results, folder):
            lecture.add_voices(w, slides, folder, voice, results, captions, reveal)
            if path:
                background(w, w.data, path, height)

        language = dict(
            e="Spanish", f="French", p="Brazilian Portuguese", i="Italian"
        ).get(voice[0], "English")
        run(
            w,
            dict(
                mode="produce",
                pages=pages,
                voice=voice,
                speech=w.data.get("speech", {}),
                focus=focus,
                language=language,
                seconds=seconds,
                audience="university students",
            ),
            done,
        )


def build(w):
    d, f = authoring.form(w, "Produce lecture")
    voice = authoring.choice(lecture.voices)
    voice.setCurrentIndex(w.narrator.voice.currentIndex())
    scope = authoring.choice(
        [
            "Entire lecture and MP4",
            "Entire lecture in editor",
            "Current slide in editor",
        ]
    )
    seconds = QSpinBox()
    seconds.setRange(10, 90)
    seconds.setValue(30)
    seconds.setSuffix(" seconds")
    quality = authoring.choice(authoring.HEIGHTS)
    quality.setCurrentText(authoring.export_height(w))
    f.addRow("Output", scope)
    f.addRow("Voice", voice)
    f.addRow("Draft length", seconds)
    f.addRow("MP4 height", quality)
    options = []
    for label in (
        "Match laser to spoken topics",
        "Reveal editable text lines",
        "Create editable subtitles",
    ):
        box = QCheckBox(label)
        box.setChecked(True)
        options.append(box)
        f.addRow(box)
    f.addRow(
        QLabel(
            "Uses existing notes and drafts blank scripts locally.\nReplaces generated voices and automatic cues.\nReview scientific content before sharing."
        )
    )
    f.addRow(authoring.buttons(d, "Produce"))
    if not d.exec():
        return
    if scope.currentIndex() == 0:
        authoring.export_height(w, quality.currentText())
    path = target(w) if scope.currentIndex() == 0 else None
    if scope.currentIndex() == 0 and not path:
        return
    render(
        w,
        [w.s] if scope.currentIndex() == 2 else w.slides,
        voice.currentText().split()[-1],
        *(box.isChecked() for box in options),
        seconds.value(),
        path,
        int(quality.currentText()),
    )


def preview(w, voice=None, settings=None):
    from .delivery import context, opening

    voice = voice or w.narrator.voice.currentText().split()[-1]
    settings = dict(settings if settings is not None else w.data.get("speech", {}))
    source = w.s.get("notes", "").strip() or "Welcome to today's lecture."
    intro = opening(source, settings, voice, **context(w.data, w.s))
    initial = (intro + "\n" + source).strip()
    text, ok = script_editor.edit(
        w,
        "Preview voice",
        "Sample speech",
        initial,
    )
    if not ok or not text.strip():
        return
    if text == initial:
        text = source
        settings.update(context(w.data, w.s))
    else:
        settings.pop("teaching", None)

    def ready(_, folder):
        d, f = authoring.form(w, "Listen • " + voice)
        player = QMediaPlayer(d)
        audio = QAudioOutput(d)
        from .device_check import configure_output
        configure_output(audio, w.workspace)
        player.setAudioOutput(audio)
        player.setSource(QUrl.fromLocalFile(str(folder / "Narration.wav")))
        play = QPushButton("Replay")
        play.clicked.connect(lambda: (player.setPosition(0), player.play()))
        f.addRow(play)
        status = QLabel("Playing the sample with current voice settings")
        player.errorOccurred.connect(lambda *_: status.setText(player.errorString()))
        f.addRow(status)
        player.play()
        d.exec()
        player.stop()
        player.setSource(QUrl())
        d.deleteLater()

    run(
        w,
        dict(
            mode="voice",
            text=text,
            voice=voice,
            **settings,
        ),
        ready,
    )


def retake(w, rate=None):
    voices = [o for o in w.layers if o.get("narration")]
    if len(voices) != 1 or not voices[0].get("produced"):
        return w.error("Use Produce lecture first to create a sentence-timed take.")
    o = voices[0]
    lines = prod.sentences(o["script"])
    if (
        o["script"] != w.s["notes"]
        or o["start"]
        or o["offset"]
        or o["length"] != w.data["assets"][o["asset"]]["frames"]
        or o.get("speech", {}) != w.data.get("speech", {})
    ):
        return w.error(
            "Produce this slide again to refresh the voice and timing first."
        )
    selected, ok = QInputDialog.getItem(
        w,
        "Retake",
        "Sentence",
        [f"{i + 1}  {line[:76]}" for i, line in enumerate(lines)],
        0,
        False,
    )
    if not ok:
        return
    idx = int(selected.split()[0]) - 1
    new, ok = QInputDialog.getText(
        w, "Retake", "Replacement using " + o["voice"], text=lines[idx]
    )
    if not ok:
        return
    if len(prod.sentences(new)) != 1:
        return w.error("Enter a single sentence.")
    try:
        script = prod.replace_sentence(o["script"], idx, new.strip())
        if len(prod.sentences(script)) != len(o["times"]):
            return w.error("Keep the sentence boundary or produce this slide again.")
        db.check_assets(w.root, dict(w.data, slides=[w.s]))
    except Exception as e:
        return w.error(e)
    old = dict(
        script=o["script"],
        opening=o.get("opening"),
        path=str(w.root / w.data["assets"][o["asset"]]["path"]),
        times=o["times"],
    )
    render(
        w,
        [w.s],
        o["voice"],
        o["focus"],
        o["subtitled"],
        o["revealed"],
        retake=dict(old=old, sentence_speed=rate, retake=idx, script=script),
    )


def equation(w):
    expr, ok = QInputDialog.getText(
        w,
        "Equation reader",
        "English • enter a formula",
        text=(w.obj or {}).get("formula", r"f=\frac{1}{T}"),
    )
    if not ok or not expr.strip():
        return
    words, ok = script_editor.edit(
        w,
        "Review spoken equation",
        "Edit before appending to the script",
        prod.read_math(expr),
    )
    if ok and words.strip():
        w.before()
        w.s["notes"] = (w.s.get("notes", "") + "\n" + words).strip()
        w.refresh()
        w.inspector.setCurrentIndex(0)


def save_text(w, srt=True):
    contents = (publishing.subtitles if srt else publishing.timestamps)(w.data)
    if not contents:
        return w.error("Create captions first.")
    suffix = ".srt" if srt else ".txt"
    name = QFileDialog.getSaveFileName(w, "Export text", "lecture" + suffix)[0]
    if name:
        try:
            with Path(name).with_suffix(suffix).open("x", encoding="utf8") as out:
                out.write(contents)
        except OSError as e:
            w.error(e)


def browse(w):
    d = QDialog(w)
    d.setWindowTitle("Lecture chapters")
    d.resize(500, 460)
    layout = QVBoxLayout(d)
    search = QLineEdit()
    search.setPlaceholderText("Search by title or script")
    layout.addWidget(search)
    listing = QListWidget()
    layout.addWidget(listing)
    for a, _, title in publishing.chapters(w.data):
        listing.addItem(publishing.stamp(a)[:8] + "     " + title)
    listing.setCurrentRow(w.i)

    def filter_rows(text):
        for i, s in enumerate(w.slides):
            listing.item(i).setHidden(
                text.casefold()
                not in (s["title"] + " " + s.get("notes", "")).casefold()
            )

        if listing.currentRow() < 0 or listing.currentItem().isHidden():
            listing.setCurrentRow(
                next(
                    (
                        i
                        for i in range(listing.count())
                        if not listing.item(i).isHidden()
                    ),
                    -1,
                )
            )

    search.textChanged.connect(filter_rows)

    def jump(*_):
        if listing.currentRow() < 0:
            return
        w.nav.setCurrentRow(listing.currentRow())
        d.accept()

    listing.itemActivated.connect(jump)
    for label, fn in [
        ("Go to slide", jump),
        ("Export timestamps", lambda: save_text(w, False)),
    ]:
        b = QPushButton(label)
        b.clicked.connect(fn)
        layout.addWidget(b)
    d.exec()
