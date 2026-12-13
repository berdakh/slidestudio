"""Academic workspaces and local production tools."""

from . import script_editor
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtCore import Qt, QSettings
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QListWidget,
    QLineEdit,
    QKeySequenceEdit,
    QDockWidget,
    QToolBar,
    QInputDialog,
    QFileDialog,
    QSpinBox,
    QMessageBox,
    QPlainTextEdit,
    QCheckBox,
)
from . import (
    authoring as ui,
    persistence as db,
    projects,
    decks,
    lab,
    teaching,
    publishing,
    speech,
)
from .assistant_ui import run


def invoke(w, fn):
    w.stop()
    try:
        fn(w)
    except Exception as exc:
        w.error(str(exc))


def button(label, fn):
    b = QPushButton(label)
    b.setAutoDefault(False)
    b.clicked.connect(lambda: fn())
    return b


def number(value, low, high):
    b = QSpinBox()
    b.setRange(low, high)
    b.setValue(value)
    return b


def palette(w):
    d = QDialog(w)
    d.setWindowTitle("Find a command")
    d.resize(570, 480)
    layout = QVBoxLayout(d)
    search = QLineEdit()
    search.setPlaceholderText("Search commands, e.g. equation, transcript or voice")
    layout.addWidget(search)
    listing = QListWidget()
    layout.addWidget(listing)
    bar = QHBoxLayout()
    layout.addLayout(bar)
    keys = QKeySequenceEdit()
    keys.setMaximumSequenceLength(1)
    bar.addWidget(keys)

    def refresh():
        listing.clear()
        for name, a in sorted(w.commands.items()):
            if name and a.isEnabled() and search.text().casefold() in name.casefold():
                listing.addItem(name + "     " + a.shortcut().toString())
                listing.item(listing.count() - 1).setData(Qt.UserRole, name)
        listing.setCurrentRow(0)

    def selected():
        return (
            listing.currentItem().data(Qt.UserRole) if listing.currentItem() else None
        )

    def assign():
        name = selected()
        if not name:
            return
        key = keys.keySequence()
        if not key.isEmpty() and (
            not any(m in key.toString() for m in ("Ctrl+", "Alt+", "Meta+"))
            or key.toString() in ("Ctrl+K", "Ctrl+Shift+E")
            or any(
                a.shortcut() == key and a != w.commands[name]
                for a in w.findChildren(QAction)
            )
        ):
            return QMessageBox.warning(
                d, "Shortcut", "Use an unassigned Ctrl, Alt or Meta combination."
            )
        a = w.commands[name]
        if a not in w.actions():
            w.addAction(a)
        a.setShortcut(key)
        w.workspace.setValue("keys/" + name, key.toString())
        refresh()

    bar.addWidget(button("Assign shortcut", assign))
    bar.addWidget(button("Run", d.accept))
    search.textChanged.connect(refresh)
    listing.itemActivated.connect(d.accept)
    search.returnPressed.connect(d.accept)
    refresh()
    search.setFocus()
    if d.exec() and selected():
        w.commands[selected()].trigger()
    d.deleteLater()


def workspace(w, head, theme):
    prefs = w.workspace = QSettings("SlideStudio", "Workspaces20")
    for dock in w.findChildren(QDockWidget):
        dock.setObjectName("panel-" + dock.windowTitle())
    for n, t in enumerate(w.findChildren(QToolBar)):
        t.setObjectName("tools-" + str(n))
    for name, a in w.commands.items():
        if name and prefs.contains("keys/" + name):
            a.setShortcut(prefs.value("keys/" + name))
            if a not in w.actions():
                w.addAction(a)
    baseline = w.saveState()
    menu = w.workspace_menu
    menu.addSeparator()
    search = button("Find   Ctrl+K", lambda: palette(w))
    search.setAccessibleName("Find a command")
    head.addWidget(search)
    menu.addAction("Find a command", lambda: palette(w), "Ctrl+K")
    menu.addAction("Save layout", lambda: prefs.setValue("layout", w.saveState()))
    menu.addAction(
        "Restore layout", lambda: w.restoreState(prefs.value("layout", baseline))
    )
    w.baseline_action = menu.addAction(
        "Reset layout", lambda: (prefs.remove("layout"), w.restoreState(baseline))
    )
    if prefs.contains("layout"):
        w.restoreState(prefs.value("layout"))

    def focus():
        if hasattr(w, "prior_layout"):
            w.restoreState(w.prior_layout)
            del w.prior_layout
            w.showNormal()
        else:
            w.prior_layout = w.saveState()
            for dock in w.findChildren(QDockWidget):
                dock.hide()
            w.top.hide()
            w.showFullScreen()

    menu.addAction("Focus mode", focus, "F11")
    contrast = menu.addAction("High contrast")
    contrast.setCheckable(True)

    def style(enabled):
        from .professional import STYLE, DARK

        theme.setEnabled(not enabled)
        w.setStyleSheet(
            STYLE
            + (DARK if w.dark else "")
            + (
                " QWidget,QLabel,QPushButton,QLineEdit,QListWidget,QTabBar::tab {background:#070707;color:#ffffff;} QWidget:focus,QTabBar::tab:selected,QListWidget::item:selected {background:#12368b;color:#fff;border:2px solid #ffdd44;}"
                if enabled
                else ""
            )
        )
        prefs.setValue("contrast", enabled)

    contrast.toggled.connect(style)
    contrast.setChecked(prefs.value("contrast", False, type=bool))
    menu.addSeparator()
    for dock in w.findChildren(QDockWidget):
        if dock.toggleViewAction() not in menu.actions():
            menu.addAction(dock.toggleViewAction())


def science(w):
    d, f = ui.form(w, "Science lab   •   Animated figures")
    prompt = QLineEdit()
    prompt.setPlaceholderText("Describe a concept or leave blank for the preset")
    kind = ui.choice(lab.EXAMPLES)
    path = QLineEdit()
    path.setPlaceholderText("Optional CSV or NPY   •   rows are samples")

    def browse():
        name = QFileDialog.getOpenFileName(
            d, "Signal data", "", "Samples (*.csv *.npy)"
        )[0]
        if name:
            path.setText(name)

    rate = number(256, 2, 1000000)
    col = number(1, 1, 9999)
    low, high = number(8, 1, 499999), number(12, 2, 500000)
    duration = number(15, 2, 120)
    for label, control in [
        ("Local MiniLM", prompt),
        ("Illustration", kind),
        ("Signal file", path),
        ("", button("Choose samples…", browse)),
        ("Sample rate • Hz", rate),
        ("Column", col),
        ("Passband low • Hz", low),
        ("Passband high • Hz", high),
        ("Duration • s", duration),
    ]:
        f.addRow(label, control)
    f.addRow(QLabel("File input uses the band filter. Panels scale independently."))
    f.addRow(ui.buttons(d, "Insert editable animation"))
    if not d.exec():
        return

    def add(name, _=None):
        s = lab.create(
            name,
            duration.value(),
            path.text().strip(),
            col.value(),
            rate.value(),
            low.value(),
            high.value(),
        )
        w.before()
        w.i += 1
        w.slides.insert(w.i, s)
        w.refresh()

    if prompt.text().strip() and not path.text().strip():
        run(w, dict(mode="lab_match", prompt=prompt.text()), add)
    else:
        add(kind.currentText())


def teach(w):
    d, f = ui.form(w, "Teaching assistant   •   Qwen3 VL")
    task = ui.choice(list(teaching.TASKS))
    target = ui.choice(
        ["Undergraduates", "Graduate students", "Beginners", "Domain experts"]
    )
    language = ui.choice(
        ["English", "Spanish", "French", "Italian", "Brazilian Portuguese"]
    )
    f.addRow("Task", task)
    f.addRow("Audience", target)
    f.addRow("Output language", language)
    f.addRow(
        QLabel("Uses this slide and its notes. Verify the draft before inserting.")
    )
    f.addRow(ui.buttons(d, "Generate locally"))
    if not d.exec():
        return
    with TemporaryDirectory() as temp:
        page = ui.snapshot(w, w.s, Path(temp) / "page.png")
        page["notes"] = w.s.get("notes", "")

        def done(drafts, _):
            box, layout = ui.form(w, "Review   •   " + task.currentText())
            box.resize(730, 560)
            text = QPlainTextEdit(drafts[0])
            layout.addRow(text)
            action = ui.choice(
                [
                    "Store instructor draft",
                    "Append to speaker notes",
                    "Replace speaker notes",
                    "Insert a new slide",
                ]
            )
            layout.addRow("Destination", action)
            layout.addRow(ui.buttons(box, "Apply reviewed text"))
            if not box.exec() or not text.toPlainText().strip():
                return
            result = text.toPlainText().strip()
            w.before()
            if action.currentIndex() == 0:
                w.s.setdefault("teaching", {})[task.currentText()] = result
            elif action.currentIndex() == 3:
                from .domain import slide, layer

                w.i += 1
                w.slides.insert(
                    w.i,
                    dict(
                        slide(),
                        title=task.currentText(),
                        layers=[
                            dict(
                                layer(text=result), x=100, y=65, w=1720, h=940, size=32
                            )
                        ],
                    ),
                )
            else:
                old = w.s.get("notes", "")
                w.s["previous_notes"] = old
                w.s["notes"] = (
                    (old + "\n" + result).strip()
                    if action.currentIndex() == 1
                    else result
                )
            w.refresh()

        run(
            w,
            dict(
                mode="draft",
                pages=[page],
                task=task.currentText(),
                audience=target.currentText(),
                language=language.currentText(),
                seconds=60,
            ),
            done,
        )


def drafts(w):
    items = w.s.get("teaching", {})
    if not items:
        return w.statusBar().showMessage("No instructor drafts on this slide.")
    key, ok = QInputDialog.getItem(
        w, "Instructor drafts", "Select", list(items), 0, False
    )
    if ok:
        text, ok = script_editor.edit(w, "Instructor draft", key, items[key])
        if ok:
            w.before()
            items[key] = text
            w.dirty = True


def voice(w):
    from . import production_ui

    d, f = ui.form(w, "Voice Studio   •   English pronunciation")
    d.resize(700, 440)
    notes = QPlainTextEdit(w.s.get("notes", ""))
    spoken = QPlainTextEdit()
    spoken.setReadOnly(True)
    f.addRow("Slide script", notes)
    f.addRow("Spoken form", spoken)

    def sync():
        try:
            spoken.setPlainText(
                speech.voice_text(
                    speech.paced(notes.toPlainText(), w.data.get("speech", {})),
                    w.data.get("speech", {}).get("terms", ""),
                )
            )
        except ValueError as e:
            spoken.setPlainText(str(e))

    notes.textChanged.connect(sync)
    sync()
    f.addRow(
        QLabel(
            "English narration expands quantities. Script captions keep the original text."
        )
    )
    f.addRow(
        button(
            "Verify existing lecture audio with Whisper",
            lambda: (d.reject(), w.commands["Quality check"].trigger()),
        )
    )
    rate = number(100, 65, 150)
    f.addRow("Sentence retake speed (%)", rate)
    f.addRow(
        button(
            "Regenerate one saved sentence",
            lambda: (d.reject(), production_ui.retake(w, rate.value() / 100)),
        )
    )
    f.addRow(ui.buttons(d, "Save edited script"))
    if d.exec() and notes.toPlainText() != w.s.get("notes", ""):
        w.before()
        w.s["previous_notes"] = w.s.get("notes", "")
        w.s["notes"] = notes.toPlainText()
        w.refresh()


def layout(w):
    choice, ok = QInputDialog.getItem(
        w,
        "Design",
        "Action",
        [
            "Title and content",
            "Two columns",
            "Toggle selected layer as master",
            "Apply background and master layers to all slides",
        ],
        0,
        False,
    )
    if not ok:
        return
    from copy import deepcopy

    if choice.startswith("Toggle"):
        if (
            not w.obj
            or w.obj["locked"]
            or w.obj["kind"] not in ("Text", "Image", "Ellipse", "Rectangle")
            or w.obj.get("auto")
        ):
            raise ValueError("Select an unlocked static design layer.")
        w.before()
        w.obj["master"] = not w.obj.get("master")
        w.statusBar().showMessage(
            "Master layer " + ("on" if w.obj["master"] else "off")
        )
    elif choice.startswith("Apply"):
        w.before()
        decks.apply_master(w.data, w.s)
    else:
        s = deepcopy(w.s)
        decks.layout(s, choice)
        w.before()
        w.slides[w.i] = s
    w.refresh()


def backup(w):
    choice, ok = QInputDialog.getItem(
        w,
        "Project tools",
        "Action",
        [
            "Create portable ZIP",
            "Compare saved version",
            "Restore missing media by checksum",
            "Checkpoint now",
        ],
        0,
        False,
    )
    if not ok:
        return
    if choice.startswith("Create"):
        path = QFileDialog.getSaveFileName(
            w, "New portable archive", "", "ZIP (*.zip)"
        )[0]
        if path:
            run(
                w,
                dict(
                    mode="portable",
                    data=w.data,
                    root=str(w.root),
                    out=str(Path(path).with_suffix(".zip")),
                ),
                lambda name, _: w.statusBar().showMessage(
                    "Extract to a folder and open manifest.json • " + name
                ),
            )
    elif choice.startswith("Compare"):
        versions = db.versions(w.root)
        if not versions:
            raise ValueError("Save more than once to create a version.")
        name, ok = QInputDialog.getItem(
            w, "Compare", "Saved version", [p.name for p in versions], 0, False
        )
        if ok:
            details = projects.diff(db.read(w.root / "recovery" / name), w.data)
            dialog, form = ui.form(w, "Changes since " + name)
            text = QPlainTextEdit("\n".join(details) or "No slide changes")
            text.setReadOnly(True)
            form.addRow(text)
            dialog.resize(660, 460)
            dialog.exec()
    elif choice.startswith("Restore"):
        folder = QFileDialog.getExistingDirectory(w, "Search for exact copies")
        if folder:

            def done(result, _):
                w.decoder.clear()
                w.refresh()
                w.statusBar().showMessage(
                    f"{result[0]} files restored • {result[1]} missing"
                )

            run(
                w,
                dict(mode="relink", data=w.data, root=str(w.root), search=folder),
                done,
            )
    else:
        db.checkpoint(w.root, w.data)
        w.statusBar().showMessage("Recovery checkpoint saved")


def publish(w):
    from .queue_ui import queue

    d, f = ui.form(w, "Publishing center")
    name = QLineEdit(w.data["title"])
    f.addRow("Lecture", name)
    checks = []
    for h, label in [
        (720, "Mobile • 720p"),
        (1080, "Lecture • 1080p"),
        (2160, "Archive • 4K UHD"),
    ]:
        b = QCheckBox(label)
        b.setChecked(h == 1080)
        checks.append((h, b))
        f.addRow("Export", b)
    f.addRow(
        QLabel(
            "Includes chapter timestamps, transcript, SRT and WebVTT when available."
        )
    )
    f.addRow(
        button(
            "Lecture series and Moodle…",
            lambda: (d.reject(), w.commands["Lecture Director"].trigger()),
        )
    )
    f.addRow(ui.buttons(d, "Choose folder and queue"))
    if not d.exec():
        return
    sizes = [h for h, b in checks if b.isChecked()]
    if not sizes:
        raise ValueError("Select an output resolution.")
    folder = QFileDialog.getExistingDirectory(w, "Output parent folder")
    if not folder:
        return
    out = publishing.delivery(w.data, Path(folder), name.text())
    q = queue(w)
    for h in sizes:
        q.add(w.data, out / f"lecture-{h}p.mp4", h)
    q.show()


def transition(w):
    o = w.obj
    if not o or o["locked"]:
        raise ValueError("Select the incoming unlocked layer.")
    earlier = [
        v
        for v in w.layers
        if v is not o
        and not v["locked"]
        and v["start"]
        < o["start"]
        < v["start"] + v["length"]
        <= o["start"] + o["length"]
        and (v["kind"] == "Audio") == (o["kind"] == "Audio")
    ]
    if not earlier:
        raise ValueError(
            "Overlap the start of this layer with the end of an earlier unlocked layer."
        )
    label, ok = QInputDialog.getItem(
        w,
        "Crossfade",
        "Outgoing clip",
        [f"{i + 1} • {v['text'][:60]}" for i, v in enumerate(earlier)],
        0,
        False,
    )
    if ok:
        prev = earlier[int(label.split()[0]) - 1]
        n = prev["start"] + prev["length"] - o["start"]
        w.before()
        prev["fade_out"] = o["fade_in"] = n
        w.redraw()


def actions(w):
    from . import mixer

    return {
        name: (lambda fn=fn: invoke(w, fn))
        for name, fn in {
            "Science lab": science,
            "Teaching assistant": teach,
            "Instructor drafts": drafts,
            "Voice Studio": voice,
            "Slide design": layout,
            "Project tools": backup,
            "Publishing center": publish,
            "Audio mixer": mixer.show,
            "Crossfade": transition,
        }.items()
    }
