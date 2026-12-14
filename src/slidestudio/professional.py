from .speech import outdated
from pathlib import Path
import sys, os
from PySide6.QtWidgets import *
from PySide6.QtGui import *
from PySide6.QtCore import *
from . import persistence as db, models, lecture, review
from .assistant_ui import run
from .timeline import Lanes


def recover(w, startup=False):
    roots = db.pending()
    if not roots:
        if not startup:
            QMessageBox.information(w, "Recovery", "No pending drafts.")
        return
    choice, ok = QInputDialog.getItem(
        w,
        "Recover changes",
        "Open an autosaved lecture",
        [str(p) for p in roots],
        0,
        False,
    )
    if not ok or not w.confirm():
        return
    root = Path(choice)
    try:
        source, data = db.recoverable(root)
        w.reset(data, root, (root / "manifest.json").exists())
        w.dirty = True
        if source.name == "previous.json":
            w.statusBar().showMessage(
                "Latest autosave unavailable. Opened the previous autosave."
            )
    except Exception as e:
        w.error(e)


def history(w):
    paths = db.versions(w.root)
    if not paths:
        return QMessageBox.information(
            w,
            "Versions",
            "Save changes to an existing project to create a previous version.",
        )
    choice, ok = QInputDialog.getItem(
        w,
        "Version history",
        "Restore a local version as an unsaved edit",
        [p.name for p in paths],
        0,
        False,
    )
    if not ok:
        return
    try:
        data = db.read(w.root / "recovery" / choice)
        w.before()
        w.data = data
        w.i = 0
        w.refresh()
    except Exception as e:
        w.error(e)


class Manager(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.setWindowTitle("Local model manager")
        self.setMinimumWidth(610)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Models run on your computer. Install also downloads any missing AI runtime packages."
            )
        )
        grid = QGridLayout()
        layout.addLayout(grid)
        self.labels = {}
        self.buttons = []
        for i, (name, (info, size, _, _)) in enumerate(models.GROUPS.items()):
            self.labels[name] = QLabel()
            for j, item in enumerate(
                [QLabel(name), QLabel(info), QLabel(size), self.labels[name]]
            ):
                grid.addWidget(item, i, j)
            for j, label in enumerate(["Install", "Verify"]):
                b = QPushButton(label)
                b.clicked.connect(lambda _, n=name, v=j: self.start(n, bool(v)))
                grid.addWidget(b, i, j + 4)
                self.buttons.append(b)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(80)
        layout.addWidget(self.log)
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self.read)
        self.proc.finished.connect(self.finish)
        self.proc.errorOccurred.connect(
            lambda _: self.log.appendPlainText(self.proc.errorString())
        )
        self.refresh()

    def refresh(self):
        for name, label in self.labels.items():
            label.setText("Present" if models.available(name) else "Missing")

    def read(self):
        self.log.appendPlainText(
            bytes(self.proc.readAllStandardOutput()).decode(errors="replace").strip()
        )

    def start(self, name, verify=False):
        if self.proc.state() != QProcess.NotRunning:
            return
        for button in self.buttons:
            button.setEnabled(False)
        self.log.setPlainText(("Checking " if verify else "Installing ") + name + "…")
        self.proc.start(
            sys.executable,
            ["-u", "-m", "slidestudio.models", name] + (["--verify"] if verify else []),
        )
        if not self.proc.waitForStarted():
            self.finish(1)

    def finish(self, code):
        self.read()
        self.refresh()
        for button in self.buttons:
            button.setEnabled(True)
        self.log.appendPlainText(
            "Completed and verified."
            if not code
            else "Could not finish. See log above."
        )

    def reject(self):
        if self.proc.state() == QProcess.NotRunning:
            super().reject()
        else:
            self.log.appendPlainText("Wait for the active installation to finish.")


class Narrator(QWidget):
    def __init__(self, w):
        super().__init__()
        self.w = w
        self.bound = None
        self.group = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 3, 14, 3)
        layout.setSpacing(2)
        self.heading = QLabel()
        self.heading.setObjectName("heading")
        layout.addWidget(self.heading)
        self.script = QPlainTextEdit()
        self.script.setPlaceholderText(
            "Write what the narrator should say on this slide…"
        )
        self.script.setMinimumHeight(46)
        layout.addWidget(self.script, 1)
        self.script.textChanged.connect(self.changed)
        self.stats = QLabel()
        layout.addWidget(self.stats)
        self.voice = QComboBox()
        self.voice.addItems(lecture.voices)
        layout.addWidget(self.voice)
        for label, fn in [
            ("Generate narration", self.generate),
            ("Play slide from start", self.play),
            (
                "Record my voice",
                lambda: w.commands["Record from start of slide…"].trigger(),
            ),
        ]:
            b = QPushButton(label)
            if label.startswith("Generate"):
                b.setObjectName("primary")
            b.clicked.connect(lambda checked=False, f=fn: f())
            layout.addWidget(b)
        self.sync()

    def sync(self):
        if self.w.checkpoint_timer.isActive():
            self.w.backup(notify=False)
        self.group = False
        s = self.w.s
        self.bound = s
        self.heading.setText(f"SLIDE {self.w.i + 1:02d}    /    SCRIPT")
        text = s.get("notes", "")
        if self.script.toPlainText() != text:
            with QSignalBlocker(self.script):
                self.script.setPlainText(text)
        track = next((o for o in s["layers"] if o.get("narration")), None)
        if track:
            for i, v in enumerate(lecture.voices):
                if v.endswith(track.get("voice", "?")):
                    self.voice.setCurrentIndex(i)
        self.update_stats()

    def update_stats(self):
        s = self.w.s
        count = len(s.get("notes", "").split())
        changed = any(outdated(o, s, self.w.data) for o in s["layers"])
        self.stats.setText(
            f"{count} words   ·   ~{round(count * 0.4 / self.w.data.get('speech', {}).get('speed', 1))}s"
            + ("   ·   Voice outdated" if changed else "")
        )

    def changed(self):
        if self.bound is not self.w.s:
            return
        if not self.group or not self.w.dirty:
            self.w.before()
        self.group = True
        self.w.s["notes"] = self.script.toPlainText()
        self.w.schedule_checkpoint()
        s = self.w.s
        item = self.w.nav.item(self.w.i)
        if item is not None:
            status = (
                "Outdated"
                if any(outdated(o, s, self.w.data) for o in s["layers"])
                else (
                    "Voice"
                    if any(o.get("narration") for o in s["layers"])
                    else ("Script" if s["notes"] else "")
                )
            )
            item.setText(
                f"{self.w.i + 1:02}   {s['title'][:22]}\n{s['frames'] / 30:.1f}s   {status}"
            )
        self.update_stats()

    def play(self):
        self.w.seek(0)
        self.w.toggle()

    def generate(self):
        w = self.w
        w.stop()
        script = w.s.get("notes", "")
        if not script.strip():
            return w.error("Write a script first.")

        if any(o.get("narration") and o["locked"] for o in w.layers):
            return w.error("Unlock the narration track first.")
        if (
            any(o.get("narration") for o in w.layers)
            and QMessageBox.question(
                w, "New take", "Replace the generated narration for this slide?"
            )
            != QMessageBox.Yes
        ):
            return
        voice = self.voice.currentText().split()[-1]
        run(
            w,
            dict(
                mode="batch",
                speech=w.data.get("speech", {}),
                voice=voice,
                scripts=[script],
            ),
            lambda _, folder: lecture.add_voices(w, [w.s], folder, voice),
        )


class Inspection(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.setWindowTitle("Lecture quality inspector")
        self.resize(720, 420)
        layout = QVBoxLayout(self)
        self.summary = QLabel()
        layout.addWidget(self.summary)
        self.list = QListWidget()
        layout.addWidget(self.list)
        self.list.itemActivated.connect(self.jump)
        self.list.itemClicked.connect(self.jump)
        b = QPushButton("Check audio mix and file integrity")
        b.clicked.connect(self.scan)
        layout.addWidget(b)
        audit = QPushButton("Compare narration with scripts using Whisper Tiny")
        audit.clicked.connect(
            lambda: run(
                w,
                dict(mode="audit", data=w.data, root=str(w.root)),
                lambda items, _: self.populate(items),
            )
        )
        layout.addWidget(audit)
        self.populate(review.inspect(w.data, w.root))

    def populate(self, issues):
        self.list.clear()
        self.summary.setText(
            f"{len(self.w.slides)} slides   •   {sum(s['frames'] for s in self.w.slides) / 30:.1f} s   •   {len(issues)} findings   •   Select a row to inspect"
        )
        for i, j, kind, message in issues:
            item = QListWidgetItem(f"{i + 1:02d}     {kind.upper():9}     {message}")
            item.setData(Qt.UserRole, (i, j))
            if kind == "Error":
                item.setForeground(QColor("#b63242"))
            self.list.addItem(item)

    def scan(self):
        run(
            self.w,
            dict(mode="review", data=self.w.data, root=str(self.w.root)),
            lambda items, _: self.populate(items),
        )

    def jump(self, item):
        i, j = item.data(Qt.UserRole)
        self.w.nav.setCurrentRow(i)
        self.w.tracks.setCurrentRow(j)
        if j >= 0:
            self.w.seek(self.w.layers[j]["start"])
        self.accept()


def diagnostics(w):
    def done(text, _):
        dlg = QDialog(w)
        dlg.setWindowTitle("System and recording diagnostics")
        dlg.resize(600, 550)
        box = QVBoxLayout(dlg)
        output = QPlainTextEdit(text)
        output.setReadOnly(True)
        box.addWidget(output)
        b = QPushButton("Copy report")
        b.clicked.connect(lambda: QApplication.clipboard().setText(text))
        box.addWidget(b)
        dlg.exec()

    run(w, dict(mode="diagnostics", folder_path=str(w.root)), done)


STYLE = """
QMainWindow {background:#dfe5ef}
QWidget {font:13px 'DejaVu Sans'; color:#233650;background:#f9fafd}
QMenuBar,QMenuBar::item {background:#162740;color:#eef5ff;padding:4px 10px}
QMenuBar::item:selected,QMenu::item:selected {background:#435aca;color:white}
QToolBar {padding:0;border:0;background:#fff}
QDockWidget::title {padding:8px 12px;background:#eaf0f8;color:#354e72;font-weight:bold}
QPushButton,QComboBox,QLineEdit,QSpinBox,QPlainTextEdit,QListWidget {border:1px solid #d5deeb;background:white;border-radius:6px;padding:6px}
QPushButton:hover {background:#edf1ff;border-color:#7b8cdf;color:#1e3db0}
QPushButton:disabled {color:#9aa6b9}
QPushButton#primary {background:#3455ca;color:white;padding:9px 13px;font-weight:bold;border:0}
QPushButton#primary:hover {background:#243f9d}
QLabel#heading {font-size:12px;color:#4260bc;font-weight:bold;padding:3px}
QPlainTextEdit {padding:10px;font-size:15px}
QPlainTextEdit:focus,QLineEdit:focus,QSpinBox:focus {border:1px solid #425bd2}
QTabBar::tab {background:#f9fafd;border-bottom:3px solid transparent;padding:7px 12px}
QTabBar::tab:selected {border-color:#365cd8;color:#254dbb;font-weight:bold}
QTabWidget::pane {border:0}
QListWidget::item {padding:6px;border-radius:4px}
QListWidget::item:selected {background:#e0e8ff;color:#1d3e9f}
QSlider::groove:horizontal {height:5px;background:#d5dfef;border-radius:2px}
QSlider::sub-page:horizontal {background:#456bea}
QSlider::handle:horizontal {background:#365acb;width:13px;margin:-4px 0;border-radius:6px}
QStatusBar {padding:2px}
QMainWindow::separator {background:#e4eaf4;width:5px;height:5px}
QDockWidget::title {background:#fff;color:#14284a;padding:9px 14px}
QWidget {background:#fff}
QMenuBar,QMenuBar::item {background:#162740;color:#eef5ff}
QMenuBar::item:selected {background:#3455ca}
QTabBar::tab {background:#fff;padding:10px 13px}
QTabBar::tab:hover {background:#edf3ff}
QScrollBar:horizontal {height:10px;background:#eef2fa}
QScrollBar::handle:horizontal {background:#94a8c9;border-radius:4px;min-width:24px}
QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal {width:0}
QPushButton:focus {border:1px solid #4b80f0}
QListWidget::item:selected {background:#eaf1ff;border:1px solid #739af5}
"""


def setup_professional(w):
    w.setStyleSheet(STYLE)
    w.setWindowIcon(QIcon(str(Path(__file__).with_name("slidestudio.svg"))))
    w.resize(1450, 910)
    w.setWindowTitle("SlideStudio Professional  •  New lecture")
    docks = {dock.windowTitle(): dock for dock in w.findChildren(QDockWidget)}
    w.menus = w.menuBar().findChildren(QMenu)
    w.commands = {a.text(): a for m in w.menus for a in m.actions()}
    w.commands.update({a.text(): a for a in w.bar.actions() if a.text()})
    w.lanes = Lanes(w)
    from .timeline import monitor_dock

    monitor_dock(w, docks["Timeline"])
    w.narrator = Narrator(w)
    w.inspector = QTabWidget()
    props = docks["Properties"]
    prop_widget = props.widget()
    prop_widget.setParent(None)
    w.inspector.addTab(w.narrator, "Narration")
    w.inspector.addTab(prop_widget, "Properties")
    from .slide_controls import sidebar
    props.setWidget(sidebar(w))
    props.setWindowTitle("Slide studio")
    props.setMinimumWidth(312)
    w.resizeDocks([docks["Slides"], props], [248, 335], Qt.Horizontal)
    w.resizeDocks([docks["Timeline"]], [212], Qt.Vertical)
    from .capture import check_wayland

    from . import authoring, production_ui as production
    from . import performance

    performance.initialize(w)

    from .queue_ui import queue

    def courses():
        from . import semester

        semester.show(w)

    def assistant():
        from . import ai_studio

        ai_studio.show(w)

    from .finishing_ui import choose

    def generate():
        w.stop()
        from .ai_studio import StudioDialog

        d = StudioDialog(w)
        d.zoom.setChecked(True)
        d.moodle.setChecked(True)
        d.exec()
        d.deleteLater()

    extra = {
        "Lecture Director": generate,
        "Transcript cuts": lambda: choose(w, "captions"),
        "Trim silence": lambda: choose(w, "pauses"),
        "Enhance voice": lambda: choose(w, "enhance"),
        "Presenter": lambda: choose(w, "presenter"),
        "Courses": courses,
        "Export queue": lambda: queue(w).show(),
        "AI Studio": assistant,
        "Performance": lambda: performance.configure(w),
        "Produce lecture": lambda: production.build(w),
        "Chapters": lambda: production.browse(w),
        "Read equation": lambda: production.equation(w),
        "Preview voice": lambda: production.preview(w),
        "Retake sentence": lambda: production.retake(w),
        "Export SRT": lambda: production.save_text(w),
        "Draft scripts": lambda: authoring.write(w),
        "Voice settings": lambda: authoring.settings(w),
        "Restore script": lambda: authoring.restore(w),
        "Test Wayland": lambda: check_wayland(w),
        "Quality check": lambda: Inspection(w).exec(),
        "Models": lambda: Manager(w).exec(),
        "Diagnostics": lambda: diagnostics(w),
        "Versions": lambda: history(w),
        "Recover": lambda: recover(w),
        "Script": lambda: w.inspector.setCurrentIndex(0),
        "Properties": lambda: w.inspector.setCurrentIndex(1),
        "Split": w.split,
        "Play / pause": w.toggle,
        "Project": w.open_project,
        "New project": w.new,
    }
    from . import academic_ui

    extra.update(academic_ui.actions(w))
    for label, fn in extra.items():
        a = QAction(label, w)
        a.triggered.connect(lambda _, f=fn: f())
        w.commands[label] = a
    w.commands["Export queue"].setShortcut("Ctrl+Shift+E")
    w.addAction(w.commands["Export queue"])
    from .advanced import setup as setup_advanced

    setup_advanced(w)
    groups = {
        "Home": [
            "Teaching assistant",
            "Science lab",
            "Lecture Director",
            "Courses",
            "AI Studio",
            "Produce lecture",
            "Chapters",
            "|",
            "Open deck",
            "Project",
            "Save",
            "|",
            "New slide",
            "Duplicate",
            "↑",
            "↓",
            "|",
            "Undo",
            "Redo",
            "|",
            "Script",
            "Quality check",
        ],
        "Insert": [
            "Slide design",
            "Science lab",
            "Text",
            "Rectangle",
            "Ellipse",
            "Image",
            "Import",
            "Insert or edit equation…",
            "LaTeX",
            "Create Manim slide…",
            "Properties",
        ],
        "Narrate": [
            "Voice Studio",
            "Teaching assistant",
            "AI Studio",
            "Preview voice",
            "Retake sentence",
            "Read equation",
            "Draft scripts",
            "Voice settings",
            "Restore script",
            "Script",
            "Narrate",
            "Narrate all slides with scripts…",
            "|",
            "Whisper captions for selected clip",
            "Models",
        ],
        "Record": [
            "Presenter",
            "Test Wayland",
            "● Record",
            "Record from start of slide…",
            "|",
            "Import",
            "Diagnostics",
        ],
        "Edit": [
            "Audio mixer",
            "Crossfade",
            "Transcript cuts",
            "Trim silence",
            "Enhance voice",
            "Play / pause",
            "Play through",
            "Clip settings",
            "Marker",
            "Link",
            "Ripple delete",
            "Split",
            "Detach audio",
            "Show waveform",
            "Reduce background noise",
            "|",
            "Properties",
            "Delete layer",
        ],
        "Animate": [
            "Science lab",
            "Crossfade",
            "Clip settings",
            "Set keyframe",
            "Clear keys",
            "Slide fade",
            "Suggest animation…",
            "Set or remove animation…",
            "Create Manim slide…",
        ],
        "Review": [
            "Project tools",
            "Instructor drafts",
            "Performance",
            "Quality check",
            "Diagnostics",
            "Models",
            "Versions",
            "Recover",
            "Save as",
        ],
        "Publish": [
            "Publishing center",
            "Lecture Director",
            "Export queue",
            "Courses",
            "Performance",
            "Produce lecture",
            "Chapters",
            "Export SRT",
            "Quality check",
            "Save",
            "Export MP4",
        ],
    }
    from .design import Tool, icon
    from .welcome import prefs, show_start

    w.dark = False
    w.ribbon = QTabBar()
    w.ribbon.setExpanding(False)
    w.ribbon.setDrawBase(False)
    w.tools = QStackedWidget()
    for group, items in groups.items():
        w.ribbon.addTab(group)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(10, 3, 10, 4)
        row.setSpacing(2)
        for label in items:
            if label == "|":
                sep = QFrame()
                sep.setFrameShape(QFrame.VLine)
                row.addWidget(sep)
                continue
            act = w.commands[label]
            b = Tool(label)
            friendly = {"↑": "Move slide up", "↓": "Move slide down"}.get(label, label)
            b.setAccessibleName(friendly)
            b.setToolTip(friendly + "  " + act.shortcut().toString())
            b.clicked.connect(lambda _, a=act: a.trigger())
            if label in ["Produce lecture", "Narrate", "● Record", "Export MP4"]:
                b.setObjectName("primary")
            row.addWidget(b)
        row.addStretch()
        scroll.setWidget(page)
        w.tools.addWidget(scroll)

    def switch(i):
        w.tools.setCurrentIndex(i)
        group = w.ribbon.tabText(i)
        if group in ("Insert", "Edit", "Animate"):
            w.inspector.setCurrentIndex(1)
        elif group in ("Home", "Narrate", "Record"):
            w.inspector.setCurrentIndex(0)

    w.ribbon.currentChanged.connect(switch)
    w.bar.hide()
    top = QToolBar()
    top.setMovable(False)
    w.addToolBar(top)
    host = QWidget()
    layout = QVBoxLayout(host)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    head = QHBoxLayout()
    head.addSpacing(8)
    start = QPushButton(" Start ")
    start.setIcon(icon("home", "#648bee"))
    start.setAccessibleName("Project dashboard")
    start.clicked.connect(lambda: show_start(w))
    head.addWidget(start)
    brand = QLabel(" SlideStudio  1.7  ")
    brand.setStyleSheet(
        "background:#243e89;color:white;padding:6px;border-radius:6px;font-size:15px;font-weight:bold"
    )
    head.addWidget(brand)
    head.addWidget(w.ribbon, 1)
    export = QPushButton("Export MP4")
    export.setIcon(icon("export", "white"))
    export.setObjectName("primary")
    export.clicked.connect(w.publish)
    theme = QPushButton("Dark mode")
    theme.setCheckable(True)

    def toggle(enabled):
        w.dark = enabled
        prefs().setValue("dark", enabled)
        for tool in w.tools.findChildren(Tool):
            tool.recolor(enabled)
        theme.setText("Light mode" if enabled else "Dark mode")
        w.setStyleSheet(STYLE + (DARK if enabled else ""))
        brand.setStyleSheet(
            "font-size:16px;font-weight:bold;color:"
            + ("#eeeeee" if enabled else "#2d46a4")
        )
        w.canvas.update()
        w.tracks.viewport().update()

    theme.toggled.connect(toggle)
    theme.setChecked(prefs().value("dark", True, type=bool))
    head.addWidget(theme)
    head.addWidget(export)
    head.addSpacing(10)
    layout.addLayout(head)
    w.tools.setFixedHeight(80)
    layout.addWidget(w.tools)
    host.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    top.addWidget(host)
    w.top = top
    academic_ui.workspace(w, head, theme)
    for action in w.bar.actions():
        if action.shortcut():
            w.addAction(action)

    for widget, label in [
        (w.nav, "Lecture slides"),
        (w.canvas, "Slide preview"),
        (w.tracks, "Timeline layers"),
        (w.slider, "Playhead in frames"),
        (w.narrator.script, "Narration script"),
        (w.narrator.voice, "Narrator voice"),
        (w.ribbon, "Ribbon commands"),
    ]:
        widget.setAccessibleName(label)
    order = [w.nav, w.narrator.script, w.tracks, w.slider, w.ribbon]

    def cycle():
        current = QApplication.focusWidget()
        current_index = next(
            (
                i
                for i, item in enumerate(order)
                if current == item or (current and item.isAncestorOf(current))
            ),
            -1,
        )
        order[(current_index + 1) % len(order)].setFocus(Qt.ShortcutFocusReason)

    w.tracks.setAccessibleDescription(
        "Brackets step one frame. Home and End jump to slide boundaries. Plus and minus zoom."
    )
    w.timeline_keys = []
    for key, fn in [
        ("[", lambda: w.seek(w.t - 1)),
        ("]", lambda: w.seek(w.t + 1)),
        ("Home", lambda: w.seek(0)),
        ("End", lambda: w.seek(w.s["frames"] - 1)),
        ("+", lambda: w.lanes.magnify(2)),
        ("-", lambda: w.lanes.magnify(0.5)),
    ]:
        shortcut = QShortcut(QKeySequence(key), w.tracks, activated=fn)
        shortcut.setContext(Qt.WidgetShortcut)
        w.timeline_keys.append(shortcut)
    w.ribbon.setFocusPolicy(Qt.StrongFocus)
    w.focus_shortcut = QShortcut(QKeySequence("F6"), w, activated=cycle)
    help_menu = w.menuBar().addMenu("Help")
    help_menu.addAction("Quick start", lambda: quick_start(w), "F1")
    help_menu.addAction(
        "About SlideStudio",
        lambda: QMessageBox.about(
            w,
            "SlideStudio Professional",
            "SlideStudio Professional 1.7.0\nLinux • Local lecture editor\nUse Review → Performance to test your encoders.",
        ),
    )


def quick_start(w):
    d = QDialog(w)
    d.setWindowTitle("Getting started • SlideStudio 1.7.0")
    d.resize(560, 380)
    layout = QVBoxLayout(d)
    info = QTextBrowser()
    info.setHtml("""<h2>Make your first video lecture</h2>
    <p><b>1. Open slides.</b> Choose Home → Open deck for PowerPoint or a Beamer PDF. Use an empty folder for the new project.</p>
    <p><b>2. Prepare the script.</b> Edit speaker notes on the right. Review → Models installs optional local AI components.</p>
    <p><b>3. Produce and review.</b> Choose Produce lecture, then check the timing and captions. Review → Quality check lists potential issues.</p>
    <p><b>4. Publish.</b> Save with Ctrl+S and use Export MP4. Keep the whole project folder for future editing.</p>
    <p><b>Canvas</b> • Double-click text to edit. Click outside or use Ctrl+Enter to apply, Esc to cancel. Use New Slide or Layout above Narration. Shift-click to select several layers and drag to move them. Use the corners to resize and the circle to rotate. Hold Shift for proportional sizing or 15° turns. Alt bypasses alignment guides.</p>
    <p><b>Timeline</b> • L locks, M mutes and S solos. Double-click a visual clip to add a keyframe. Drag its diamond to retime it or right-click it to remove it. Workspace → Send timeline to display lets you choose a monitor.</p>
    <p><b>AI Studio</b> • Add slides or saved projects, select voice and subtitles, then choose an output folder. Reuse the same folder for incremental builds. Review AI drafts and transcriptions before sharing.</p>
    <p><b>Courses</b> • Save a semester folder, import produced lectures and review quiz drafts. Export student SCORM and instructor XML separately. Insert → LaTeX uses optional TeX Live.</p>
    <p><b>Keyboard</b> • F6 cycles panels. Ctrl+O opens a project. Ctrl+Shift+S saves a copy. Ctrl+Z undoes edits.</p>""")
    layout.addWidget(info)
    b = QPushButton("Close")
    b.clicked.connect(d.accept)
    layout.addWidget(b)
    d.exec()
    d.deleteLater()


DARK = """
QMenu,QToolButton,QTableWidget,QHeaderView::section {background:#282828;color:#efefef}
QToolButton {padding:4px 12px;border:1px solid #505050;border-radius:4px}
QToolButton:hover,QMenuBar::item:selected,QMenu::item:selected {background:#454545;color:white}
QToolButton::menu-button {width:13px}
QToolButton::menu-indicator {subcontrol-position:right center}
QWidget,QMainWindow,QTabBar::tab {background:#222222;color:#ededed}
QDockWidget::title,QToolBar,QMenuBar,QMenuBar::item {background:#191919;color:#d9d9d9}
QLabel#heading,QTabBar::tab:selected {color:#f4f4f4}
QPushButton,QComboBox,QListWidget,QTreeWidget,QLineEdit,QPlainTextEdit,QSpinBox,QDoubleSpinBox {background:#303030;color:#fafafa;border:1px solid #484848;selection-background-color:#3558a9;selection-color:white}
QPushButton:hover,QListWidget::item:selected {background:#454545;color:white}
QPushButton#primary {background:#365ed4}
QSlider::groove:horizontal {background:#494949}
QMainWindow::separator,QScrollBar:horizontal {background:#111111}
QTabBar::tab:hover,QListWidget::item:selected {background:#404040;color:white}
"""
