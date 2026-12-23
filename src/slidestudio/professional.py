from . import natural
from .speech import outdated
from pathlib import Path
import sys, os
from PySide6.QtWidgets import *
from PySide6.QtGui import *
from PySide6.QtCore import *
from . import persistence as db, models, lecture, personal_voice, pocket_voice, pointer, review
from .assistant_ui import run
from .domain import DEFAULT_NARRATOR_VOICE
from .timeline import Lanes
from .platform_support import LINUX, LINUX_ONLY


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
    if ok:
        restore_draft(w, Path(choice))


def restore_draft(w, root):
    from . import documents
    for i, other in enumerate(w.documents):
        if other is not w and other.root.resolve() == root.resolve():
            documents.request(w, lambda: documents.switch(w, i))
            return
    if not w.confirm():
        return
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
            "Save the project to start keeping manual and automatic versions.",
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
    def __init__(self, w, *, personal_only=False):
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
        groups = {} if personal_only else dict(models.GROUPS)
        if not personal_only:
            groups = {pocket_voice.NAME: ("Alba and Stuart, English", "About 1.5 GiB", [], ""), **groups}
        groups[personal_voice.NAME] = ("Personal English narration", "Several GiB", [], "")
        for i, (name, (info, size, _, _)) in enumerate(groups.items()):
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
            ready = (
                personal_voice.available() if name == personal_voice.NAME
                else models.available(name)
            )
            label.setText("Present" if ready else "Missing")

    def read(self):
        self.log.appendPlainText(
            bytes(self.proc.readAllStandardOutput()).decode(errors="replace").strip()
        )

    def start(self, name, verify=False):
        if not LINUX:
            self.log.setPlainText(LINUX_ONLY)
            return
        if self.proc.state() != QProcess.NotRunning:
            return
        for button in self.buttons:
            button.setEnabled(False)
        self.log.setPlainText(("Checking " if verify else "Installing ") + name + "…")
        module = {
            personal_voice.NAME: ["slidestudio.personal_voice"],
            pocket_voice.NAME: ["slidestudio.pocket_voice"],
        }.get(name, ["slidestudio.models", name])
        self.proc.start(sys.executable, ["-u", "-m", *module, *(["--verify"] if verify else [])])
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
        self.select_project_voice(w.data)
        from . import capture
        layout.addWidget(self.voice)
        for label, fn in [
            ("Generate narration", self.generate),
            ("Use my voice…", self.generate_personal),
            ("Play slide from start", self.play),
            (
                "Record my voice",
                lambda: capture.record_voice(w),
            ),
        ]:
            b = QPushButton(label)
            if label.startswith("Generate"):
                b.setObjectName("primary")
            if label == "Use my voice…":
                b.setToolTip("Generate English narration from a WAV recording of your voice")
            b.clicked.connect(lambda checked=False, f=fn: f())
            layout.addWidget(b)
        self.sync()

    def select_project_voice(self, data):
        voice = data.get("narrator_voice", DEFAULT_NARRATOR_VOICE)
        index = next(
            (i for i, label in enumerate(lecture.voices) if label.split()[-1] == voice),
            next(i for i, label in enumerate(lecture.voices) if label.endswith(DEFAULT_NARRATOR_VOICE)),
        )
        self.voice.setCurrentIndex(index)

    def sync(self):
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
        settings = self.w.data.get("speech", {})
        seconds = (
            natural.seconds(count, settings)
            if natural.active(settings)
            else count * 0.4 / settings.get("speed", 1)
        )
        self.stats.setText(
            f"{count} words   ·   ~{round(seconds)}s"
            + ("   ·   Voice outdated" if changed else "")
        )

    def changed(self):
        if self.bound is not self.w.s:
            return
        if not self.group or not self.w.dirty:
            self.w.before()
        self.group = True
        self.w.s["notes"] = self.script.toPlainText()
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

    def generate_personal(self):
        if not self.w.s.get("notes", "").strip():
            return self.w.error("Write a script first.")
        if not personal_voice.available():
            manager = Manager(self.w, personal_only=True)
            manager.exec()
            manager.deleteLater()
            if not personal_voice.available():
                return
        reference, _ = QFileDialog.getOpenFileName(
            self, "Choose a clean WAV recording of your voice", "", "WAV audio (*.wav)",
        )
        if reference:
            self.generate(reference=reference)

    def generate(self, *, reference=None):
        from .delivery import context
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
        voice = personal_voice.VOICE if reference else self.voice.currentText().split()[-1]
        run(
            w,
            dict(
                mode="batch",
                speech=w.data.get("speech", {}),
                voice=voice,
                scripts=[script],
                contexts=[context(w.data, w.s)],
                **({"reference": reference} if reference else {}),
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
QTabBar::tab {background:#f9fafd;border-bottom:3px solid transparent;padding:6px 6px}
QTabBar::tab:selected {border-color:#365cd8;color:#254dbb;font-weight:bold}
QTabWidget::pane {border:0}
QListWidget::item {padding:6px;border-radius:4px}
QListWidget::item:selected {background:#e0e8ff;color:#1d3e9f}
QSlider::groove:horizontal {height:5px;background:#d5dfef;border-radius:2px}
QSlider::sub-page:horizontal {background:#456bea}
QSlider::handle:horizontal {background:#365acb;width:13px;margin:-4px 0;border-radius:6px}
QStatusBar {padding:2px}
QMainWindow::separator {background:#e4eaf4;width:5px;height:5px}
QDockWidget::title {background:#f3f5f9;color:#14284a;padding:5px 10px}
QWidget {background:#fff}
QMenuBar,QMenuBar::item {background:#f1f4f9;color:#213450}
QMenuBar::item:selected {background:#3455ca;color:white}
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
    w.setWindowTitle("New lecture")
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
    from .x11 import check as check_x11

    from . import authoring, presentation, production_ui as production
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
        "Present": lambda: presentation.present(w),
        "Present from start": lambda: presentation.present(w, from_start=True),
        "Courses": courses,
        "Export queue": lambda: queue(w).show(),
        "AI Studio": assistant,
        "Performance": lambda: performance.configure(w),
        "Produce lecture": lambda: production.build(w),
        "Chapters": lambda: production.browse(w),
        "Read equation": lambda: production.equation(w),
        "Preview voice": lambda: production.preview(w),
        "Retake sentence": lambda: production.retake(w),
        "Pointer targets": lambda: pointer.edit(w),
        "Export SRT": lambda: production.save_text(w),
        "Draft scripts": lambda: authoring.write(w),
        "Voice settings": lambda: authoring.settings(w),
        "Restore script": lambda: authoring.restore(w),
        "Test X11": lambda: check_x11(w),
        "Test Wayland": lambda: check_wayland(w),
        "Quality check": lambda: Inspection(w).exec(),
        "Models": lambda: Manager(w).exec(),
        "Diagnostics": lambda: diagnostics(w),
        "Versions": lambda: history(w),
        "Recover": lambda: recover(w),
        "Script": lambda: w.inspector.setCurrentIndex(0),
        "Properties": lambda: w.inspector.setCurrentIndex(1),
        "Split": w.split,
        "Play / pause": w.toggle_timeline,
        "Project": w.open_project,
        "New project": w.new,
    }
    from . import academic_ui

    extra.update(academic_ui.actions(w))
    for label, fn in extra.items():
        a = QAction(label, w)
        a.triggered.connect(lambda checked=False, f=fn: f())
        w.commands[label] = a
    for label, shortcut in [
        ("Export queue", "Ctrl+Shift+E"),
        ("Present", "Shift+F5"),
        ("Present from start", "F5"),
    ]:
        w.commands[label].setShortcut(shortcut)
        w.addAction(w.commands[label])
    from .advanced import setup as setup_advanced

    setup_advanced(w)
    from .design import Tool, icon
    from .welcome import prefs, show_start

    w.dark = False
    w.ribbon = QTabBar()
    w.ribbon.setStyleSheet("QTabBar::tab {padding:6px 7px;font-size:13px}")
    w.ribbon.setExpanding(False)
    w.ribbon.setElideMode(Qt.ElideNone)
    w.ribbon.setDrawBase(False)
    w.tools = QStackedWidget()
    from . import workspace

    w.left, w.right = docks["Slides"], props
    workspace.build(w)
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
    brand = QLabel(" SlideStudio  2.2 ")
    brand.setStyleSheet(
        "background:#243e89;color:white;padding:6px;border-radius:6px;font-size:15px;font-weight:bold"
    )
    head.addWidget(brand)

    head.addWidget(w.ribbon, 1)
    export = QPushButton("Export MP4")
    export.setIcon(icon("export", "white"))
    export.setObjectName("primary")
    export.clicked.connect(w.publish)
    theme = w.theme_button = QPushButton("Dark mode")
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
    w.tools.setFixedHeight(74)
    layout.addWidget(w.tools)
    host.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    top.addWidget(host)
    w.top = top
    academic_ui.workspace(w, head, theme)
    workspace.panels(w)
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
    def gpu_setup():
        if not LINUX:
            return w.error(LINUX_ONLY)
        from .setup_ui import show_setup

        show_setup(w)

    settings_menu = w.menuBar().addMenu("Settings")
    w.commands["GPU and AI Setup"] = settings_menu.addAction("GPU && AI Setup…", gpu_setup)
    from . import device_check
    title = "Microphone, speakers and camera…"
    w.commands[title] = settings_menu.addAction(title, lambda: device_check.show(w) if LINUX else w.error(LINUX_ONLY))
    from .recording_folders import FolderSettings
    title = "Projects and backups…"
    w.commands[title] = settings_menu.addAction(title, lambda: FolderSettings(w).exec())
    settings_menu.addAction(w.commands["Performance"])
    settings_menu.addAction(w.commands["Models"])
    help_menu = w.help_menu = w.menuBar().addMenu("Help")
    from .reliability import show_health
    title = "System health and recovery"
    w.commands[title] = help_menu.addAction(title, lambda: show_health(w))
    from .log_viewer import show_logs
    title = "Error logs…"
    w.commands[title] = help_menu.addAction(title, lambda: show_logs(w))
    help_menu.addAction("Quick start", lambda: quick_start(w), "F1")
    help_menu.addAction(
        "About SlideStudio",
        lambda: QMessageBox.about(
            w,
            "SlideStudio Professional",
            "SlideStudio Professional 2.2.0\nLinux • Local lecture editor\nUse Review → Performance to test your encoders.",
        ),
    )


def quick_start(w):
    d = QDialog(w)
    d.setWindowTitle("Getting started • SlideStudio 2.2.0")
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


STYLE += """
QPushButton#documentButton {padding:3px 7px;font-size:12px}
QTabBar#documents::tab {font-size:12px;padding:4px 10px}
QLabel#groupName {font-size:10px;letter-spacing:1px;color:#777}
QTabWidget#inspector QTabBar::tab {font-size:12px;padding:7px 3px}
QToolBar QToolButton {padding:3px}
QToolButton {padding:3px 5px;border:1px solid #d1d9e5;background:#f9fbff;color:#274269;border-radius:4px}
QToolButton:hover {background:#e1ebff}
QToolButton:checked {background:#e0eaff;color:#174dad;border-color:#87a8f3}
QToolButton:disabled {color:#8794a4}
QToolButton#formatButton {padding:0px 1px}
QToolButton#layoutArrow {padding:9px 16px 9px 6px}
QFrame#selectionTools {border:1px solid #94a3b8;border-radius:5px;background:#f0f3fa}
QToolBar QToolButton:hover {background:#d6e3fa}
"""
# The greys, text and accents of Pop!_OS's dark appearance: header 363636, window 303030, fields 272727, text cccccc,
# teal for selection and focus, orange for what is switched on, green for the main action. Flat, with 4 px corners.
DARK = """
QWidget,QMainWindow,QTabBar::tab {background:#303030;color:#cccccc}
QToolTip {background:#1f1f1f;color:#eeeeee;border:1px solid #4a4a4a}
QMenuBar,QMenuBar::item,QToolBar {background:#363636;color:#dddddd}
QMenu,QTableWidget,QHeaderView::section {background:#2b2b2b;color:#dddddd}
QHeaderView::section {border:0;border-bottom:1px solid #1f1f1f;padding:5px}
QMenuBar::item:selected,QMenu::item:selected {background:#4a4a4a;color:white}
QMenu::item:disabled {color:#7e7e7e}
QMenu::separator {height:1px;background:#454545;margin:4px 8px}
QLabel#groupName {color:#a0a0a0}
QLabel#heading {color:#eeeeee}
QListWidget,QTreeWidget,QTableWidget,QLineEdit,QPlainTextEdit,QTextEdit,QTextBrowser,QSpinBox,QDoubleSpinBox {background:#272727;color:#e2e2e2;border:1px solid #1c1c1c;border-radius:4px;selection-background-color:#94ebeb;selection-color:#000000}
QPushButton,QComboBox,QToolButton {background:#3f3f3f;color:#e2e2e2;border:1px solid #222222;border-radius:4px}
QComboBox QAbstractItemView {background:#2b2b2b;color:#dddddd;border:1px solid #1c1c1c;selection-background-color:#4a4a4a;selection-color:white}
QComboBox::drop-down {border:0;width:18px}
QSpinBox::up-button,QDoubleSpinBox::up-button,QSpinBox::down-button,QDoubleSpinBox::down-button {background:#3f3f3f;border:0;width:16px}
QSpinBox::up-button:hover,QDoubleSpinBox::up-button:hover,QSpinBox::down-button:hover,QDoubleSpinBox::down-button:hover {background:#565656}
QToolButton {padding:3px 6px}
QToolButton::menu-button {width:13px}
QToolButton::menu-indicator {subcontrol-position:right center}
QPushButton:hover,QComboBox:hover,QToolButton:hover {background:#4b4b4b;color:white;border-color:#222222}
QPushButton:checked,QToolButton:checked {background:#272727;color:#fbb86c;border:1px solid #8a6a45}
QPushButton:disabled,QComboBox:disabled,QToolButton:disabled {background:#343434;color:#7e7e7e;border-color:#2a2a2a}
QLineEdit:disabled,QPlainTextEdit:disabled,QSpinBox:disabled,QDoubleSpinBox:disabled {background:#2d2d2d;color:#7e7e7e;border-color:#2a2a2a}
QLabel:disabled,QCheckBox:disabled,QRadioButton:disabled {color:#7e7e7e}
QTabBar::tab:selected {background:#303030;color:#ffffff;border-color:#fbb86c}
QTabBar::tab:hover:!selected {background:#3f3f3f;color:white}
QListWidget::item:hover,QTreeWidget::item:hover {background:#333333}
QListWidget::item:selected,QTreeWidget::item:selected {background:#404747;color:white;border-color:#94ebeb}
QPushButton:focus,QComboBox:focus,QLineEdit:focus,QPlainTextEdit:focus,QTextEdit:focus,QSpinBox:focus,QDoubleSpinBox:focus {border-color:#94ebeb}
QFrame#selectionTools {background:#363636;border-color:#555555}
QSlider::groove:horizontal {background:#1f1f1f}
QSlider::sub-page:horizontal {background:#6acad8}
QSlider::handle:horizontal {background:#dddddd}
QScrollBar:horizontal,QScrollBar:vertical {background:#2b2b2b;border:0}
QScrollBar:vertical {width:10px}
QScrollBar::handle:horizontal,QScrollBar::handle:vertical {background:#5c5c5c;border-radius:4px}
QScrollBar::handle:vertical {min-height:24px}
QScrollBar::handle:horizontal:hover,QScrollBar::handle:vertical:hover {background:#7a7a7a}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
QMainWindow::separator {background:#262626}
"""

# Static edges and pressed states. No animations or offscreen widget effects
# run while the canvas, meters and timeline are playing.
STYLE += """
QDockWidget::title {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #fafcff,stop:1 #e5ebf4);border-top:1px solid #ffffff;border-bottom:1px solid #cad3e0;padding:4px 10px}
QPushButton:enabled:!checked,QToolButton:enabled:!checked {border-top-color:#e3e9f0;border-bottom-color:#b8c4d5}
QPushButton:pressed,QToolButton:pressed {background:#dce7fc;border-color:#7093d6}
QPushButton#primary {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #4869df,stop:1 #2b49bb);border:1px solid #2a49b4;border-top-color:#7692ff;border-bottom-color:#203a99;padding:8px 12px}
QPushButton#primary:pressed {background:#213887}
QTabBar::tab:selected {background:#eaf1ff}
QMenu {border:1px solid #bdc9db}
"""
ART = Path(__file__).parent.as_posix()
DARK += f"""
QComboBox::down-arrow {{image:url("{ART}/arrow-down.svg");width:10px;height:6px}}
QSpinBox::down-arrow,QDoubleSpinBox::down-arrow {{image:url("{ART}/arrow-down.svg");width:8px;height:5px}}
QSpinBox::up-arrow,QDoubleSpinBox::up-arrow {{image:url("{ART}/arrow-up.svg");width:8px;height:5px}}
"""
DARK += """
QDockWidget::title {background:#363636;border:0;border-bottom:1px solid #262626;color:#eeeeee}
QPushButton:enabled:!checked,QToolButton:enabled:!checked {border-top-color:#4d4d4d;border-bottom-color:#1c1c1c}
QPushButton:pressed,QToolButton:pressed {background:#2a2a2a;border-color:#1c1c1c}
QPushButton#primary {background:#90cfb0;color:#000000;border:1px solid #6fa98c;border-radius:4px}
QPushButton#primary:hover {background:#a6dcc2;color:#000000}
QPushButton#primary:pressed {background:#78b698;color:#000000}
QPushButton#primary:disabled {background:#3a433e;color:#8a8a8a;border-color:#2a2a2a}
QMenu {border:1px solid #1c1c1c}
"""
