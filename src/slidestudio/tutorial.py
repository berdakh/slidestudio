"""Offline tutorial and command reference built from the live editor."""

from html import escape

from PySide6.QtCore import QEvent, QObject, QSize, Qt
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenu,
    QMenuBar,
    QPushButton,
    QTabBar,
    QTextBrowser,
    QToolTip,
    QVBoxLayout,
    QWizard,
    QWizardPage,
)
from shiboken6 import isValid

from .hints import HINTS, clean
from .workspace import CONTEXT, PAGES

LESSONS = [
    (
        "Your first lecture",
        "Start with a short example",
        "Choose Start → Open starter project to explore a 15-second lecture. Use New tab first if you want to keep another lecture open.",
        "Select a slide on the left. Press Play / Pause above the timeline to preview it. Select a layer to see the tools that apply to it.",
        "Try it • Double-click a title, change a word and click outside the box. Press Ctrl+Z to undo.",
    ),
    (
        "Menus and ribbon",
        "Make room for your slides",
        "The top menu contains project and setup commands. The ribbon below it groups buttons by task. The last tab changes with your selection. Hover over a command to see what it does.",
        "Use Ribbon at the bottom or Ctrl+Shift+R to hide both rows of the ribbon. Ctrl+F1 hides just the command icons. Use Menu or Ctrl+Shift+M to toggle the menu bar separately.",
        "Try it • Press F11 for focus mode. Press F11 again to restore your panels. Ctrl+K finds a command by name.",
    ),
    (
        "Projects and recovery",
        "Keep every lecture editable",
        "New tab starts a separate lecture. Open tab loads another project’s manifest.json. Each tab has its own undo history. Switching tabs stops playback.",
        "Save with Ctrl+S. Keep the whole folder together because the manifest references the media inside it. Use Ctrl+Shift+S for a separate copy.",
        "After an interruption, choose Recover changes at startup or Review → Recover. Save the recovered lecture before making further edits. Review → Versions lists earlier saves.",
    ),
    (
        "Slide navigator",
        "Build a deck on the left",
        "Use Insert → Open deck for a new PowerPoint or Beamer PDF lecture. Rendered pages preserve appearance. Editable objects let you change supported text and shapes.",
        "Use Insert → Import slides to add pages to this project. Use Layout on the right to choose a new slide with placeholders. Drag thumbnails to reorder slides.",
        "Try it • Right-click a thumbnail to duplicate it or skip it in the full MP4. The size slider changes the thumbnails without changing your video.",
    ),
    (
        "Canvas and text",
        "Edit what viewers will see",
        "The center canvas previews the selected slide at the playhead. Double-click text to edit it. Select words to format them. Ctrl+Enter applies a change and Esc cancels.",
        "Drag an object to move it. Use a corner handle to resize and the circular handle to rotate. Shift-click multiple objects, then use Align.",
        "Try it • Paste a picture with Ctrl+V or use Insert → Image. Right-click an object for commands specific to that layer.",
    ),
    (
        "Inspector and layers",
        "Find an object behind another",
        "The right panel has Narration, Properties, Layers and Media. Properties changes the selection. Layers shows which objects sit on top. Media lets you reuse an imported file.",
        "Use Raise or Lower to change the order. Pin keeps your inspector tab open as you change ribbon tabs.",
        "Try it • Click Inspector at the bottom to hide the panel. Click it again to restore it. Slides and Timeline work the same way.",
    ),
    (
        "Scripts and voices",
        "Give each slide a voice",
        "Open Lecture → Edit script for a large writing area. Apply script updates the notes. It does not replace an existing audio take until you regenerate narration.",
        "Use Narrate → Voice settings to change speed, pronunciations and pauses. Begin each paragraph on a new line. Start points with • or 1. followed by a space. A written [pause 1.2] sets a specific gap.",
        "Try it • Preview the voice, then Generate narration. Produce lecture adds sentence timing for captions and retakes. Review any AI-generated wording.",
    ),
    (
        "Recording and video",
        "Add a screen recording or a video",
        "Choose Record to select a screen, microphone or camera. Run Test X11 on an X11 desktop. On Wayland, approve the screen sharing prompt.",
        "Video slide gives each imported file its own slide. Import adds media to the current slide at the playhead.",
        "Try it • Select a video on the timeline and choose Detach audio. You can now move the soundtrack independently.",
    ),
    (
        "Timeline and sound",
        "Control timing at the bottom",
        "Each row is a layer. The vertical playhead marks the frame shown on the canvas. Drag a clip to move it or drag its ends to trim it. Snap helps line up edges.",
        "Select a clip and place the playhead inside it before choosing Split. Use the audio mixer to balance voice and background sound.",
        "Try it • With the timeline focused, use [ and ] to step one frame. Home and End jump to the slide boundaries. Use + and − to zoom.",
    ),
    (
        "Equations and motion",
        "Illustrate an explanation",
        "Use Insert → Equation for built-in math rendering or LaTeX for the local TeX installation. Edit equation reopens the source. Read equation lets you review spoken math before adding it to your notes.",
        "Select a visual layer. Set a keyframe at the first position, move the playhead, change the position and set another keyframe. Play through the change.",
        "Try it • Open Science lab to explore editable signal diagrams or use Manim for a supported mathematical animation.",
    ),
    (
        "Local AI and setup",
        "Check your computer before generating",
        "Choose Settings → GPU & AI Setup. Scan again checks hardware and installed files. Detect, Install & Test asks for confirmation before downloading missing components.",
        "During downloads the time estimate applies to the current file. Stop download keeps completed files. Test all checks installed models offline.",
        "Kokoro or Pocket TTS reads scripts, Whisper transcribes audio and Qwen drafts notes. A CPU can run these tools. A dedicated GPU is optional.",
    ),
    (
        "Review and export",
        "Deliver a lecture and keep the source",
        "Use Review → Quality check and listen at slide boundaries. Check captions, chapter names, voice levels and slides marked to skip.",
        "Choose Export MP4. Render one slide first to check the result. Use Export queue to check progress, then render the whole lecture.",
        "Publish also offers SRT subtitles, PDF and PowerPoint. Keep your project folder so you can change the original layers later.",
    ),
]


def shortcut(action):
    return action.shortcut().toString() if action and isValid(action) else ""


def help_text(label, action=None):
    body = HINTS.get(clean(label))
    if not body:
        return ""
    key = shortcut(action)
    return (
        label.strip().replace("&&", "&")
        + ("   ·   " + key if key else "")
        + "\n"
        + body
    )


def button_tip(b, w):
    label = b.accessibleName() or b.text()
    if b is w.add_slide_button:
        return "New Slide\nInsert an editable title and main point after the current slide."
    if b is w.ribbon_button:
        label = "Ribbon"
    if b is w.menu_button:
        label = "Menu bar"
    if b is w.compact_button:
        return help_text(b.text())
    if b is w.theme_button:
        label = b.text()
    if label in ("+", "−"):
        return "Zoom the timeline " + (
            "in for finer edits." if label == "+" else "out to see more time."
        )
    if label.startswith("Toggle "):
        return b.toolTip()
    if clean(label) not in HINTS:
        label = b.text()
    return help_text(label, w.commands.get(label))


def menu_tips(menu):
    menu.setToolTipsVisible(True)
    if hasattr(QApplication.instance(), "slide_hints"):
        menu.installEventFilter(QApplication.instance().slide_hints)
    for action in menu.actions():
        label = action.text()
        hint = help_text(label, action)
        if hint:
            action.setToolTip(hint)
            action.setStatusTip(HINTS[clean(label)])


class Hover(QObject):
    """Handle late-created context menus and dialogs without caching references."""

    def dialog_focus(self, old, current):
        if current is None:
            return
        window = current.window()
        if not isinstance(window, QDialog) or (
            old is not None and old.window() is window
        ):
            return
        for button in window.findChildren(QAbstractButton):
            if not button.toolTip():
                button.installEventFilter(self)
        for tab in window.findChildren(QTabBar):
            tab.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() != QEvent.ToolTip:
            return False
        if isinstance(obj, (QMenu, QMenuBar)):
            a = obj.actionAt(event.pos())
            if not a or a.isSeparator():
                return False
            tip = help_text(a.text(), a)
        elif isinstance(obj, QTabBar):
            i = obj.tabAt(event.pos())
            if i < 0 or obj.objectName() == "documents":
                return False
            label = obj.tabText(i)
            tip = help_text(label)
            if obj.accessibleName() == "Ribbon commands" and i == obj.count() - 1:
                tip = f"{label} tools\nEdit the selected {label.lower()}. This tab changes with your selection."
            elif label == "Narration":
                tip = "Narration\nEdit this slide’s script, select a voice or record your own."
        elif isinstance(obj, QAbstractButton) and not obj.toolTip():
            tip = help_text(obj.accessibleName()) or help_text(obj.text())
            if obj.text() == "Pin":
                tip = "Pin this project near the top of Recent projects."
            if not tip and obj.isCheckable() and obj.text():
                tip = "Turn " + obj.text().strip() + " on or off."
        else:
            return False
        if not tip:
            return False
        QToolTip.showText(
            event.globalPos(),
            tip,
            obj,
            obj.rect()
            if isinstance(obj, QAbstractButton)
            else (
                obj.tabRect(i) if isinstance(obj, QTabBar) else obj.actionGeometry(a)
            ),
        )
        return True


def entries(w):
    locations = {}
    for pages in (PAGES, CONTEXT):
        for tab, groups in pages.items():
            for group, labels in groups:
                for label in labels.split("|"):
                    locations.setdefault(label, []).append(f"{tab} → {group}")
    actions = {k: v for k, v in w.commands.items() if isValid(v)}
    for top in w.menuBar().actions():
        if top.menu():
            for a in top.menu().actions():
                if a.text() and clean(a.text()) in HINTS:
                    actions.setdefault(a.text(), a)
                    locations.setdefault(a.text(), []).append(top.text() + " menu")
    for name, a in sorted(actions.items()):
        if name and clean(name) in HINTS:
            yield (
                name,
                HINTS[clean(name)],
                locations.get(name, ["Find a command • Ctrl+K"]),
                shortcut(a),
            )


class Guide(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.setWindowTitle("Tutorial and command guide")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(
            QSize(890, 570).boundedTo(
                w.screen().availableGeometry().size() - QSize(50, 90)
            )
        )
        self.setSizeGripEnabled(True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(12)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(
            "Search topics and commands, e.g. pause, detach audio, Ctrl+S"
        )
        self.search.setAccessibleName("Search tutorial and commands")
        outer.addWidget(self.search)
        body = QHBoxLayout()
        outer.addLayout(body, 1)
        self.topics = QListWidget()
        self.topics.setAccessibleName("Tutorial topics")
        self.topics.setMinimumWidth(200)
        self.topics.setMaximumWidth(265)
        self.topics.setStyleSheet("QListWidget::item {padding: 6px;}")
        body.addWidget(self.topics)
        self.page = QTextBrowser()
        self.page.setAccessibleName("Instructions")
        self.page.setStyleSheet("QTextBrowser {font-size:15px;padding:14px;}")
        body.addWidget(self.page, 1)
        foot = QHBoxLayout()
        outer.addLayout(foot)
        self.count = QLabel()
        foot.addWidget(self.count)
        foot.addStretch()
        self.back = QPushButton("Back")
        self.next = QPushButton("Next")
        self.next.setObjectName("primary")
        close = QPushButton("Close")
        for b in (self.back, self.next, close):
            b.setAutoDefault(False)
            foot.addWidget(b)
        self.back.clicked.connect(
            lambda: self.topics.setCurrentRow(self.topics.currentRow() - 1)
        )
        self.next.clicked.connect(
            lambda: self.topics.setCurrentRow(self.topics.currentRow() + 1)
        )
        close.clicked.connect(self.close)
        self.items = []
        for n, (topic, title, *paragraphs) in enumerate(LESSONS, 1):
            self.items.append((f"{n:02d}    {topic}", title, paragraphs))
        for name, description, paths, key in entries(w):
            self.items.append(
                (
                    name,
                    name,
                    [description, "Find it in  " + "   /   ".join(paths)]
                    + (["Keyboard shortcut  " + key] if key else []),
                )
            )
        self.topics.currentRowChanged.connect(self.show_page)
        self.search.textChanged.connect(self.filter)
        self.filter("")

    def filter(self, query):
        self.topics.clear()
        self.matches = [
            item
            for item in self.items
            if all(
                token in " ".join([item[0], item[1], *item[2]]).casefold()
                for token in query.casefold().split()
            )
        ]
        self.topics.addItems([item[0] for item in self.matches])
        self.topics.setCurrentRow(0)
        self.show_page(self.topics.currentRow())

    def show_page(self, row):
        self.back.setEnabled(row > 0)
        self.next.setEnabled(0 <= row < self.topics.count() - 1)
        if row < 0:
            self.page.setPlainText(
                "No matches. Try a shorter word or clear the search to see all topics."
            )
            self.count.setText("No results")
            return
        label, title, paragraphs = self.matches[row]
        lesson = label[:2].isdigit()
        self.count.setText(
            (
                f"Lesson {int(label[:2])} of {len(LESSONS)}"
                if lesson
                else "Command guide"
            )
            if not self.search.text()
            else f"Result {row + 1} of {len(self.matches)}"
        )
        self.page.setHtml(
            "<h2>"
            + escape(title)
            + "</h2>"
            + "".join(
                "<p style='line-height:135%;margin-bottom:14px'>" + escape(p) + "</p>"
                for p in paragraphs
            )
        )
        self.page.verticalScrollBar().setValue(0)


def open_guide(w):
    d = w.findChild(Guide)
    if d is None:
        d = Guide(w)
    d.show()
    d.raise_()
    d.activateWindow()
    d.search.setFocus()


TOUR = [
    (
        "Open or start a lecture",
        "Use Start to create a project, open a recent lecture, or try the starter project.",
        "Open deck imports PowerPoint or PDF slides. Save the project folder to keep the slides and their media together.",
    ),
    (
        "Prepare your slides",
        "The slide list on the left is where you select, reorder, and duplicate slides. Edit text, images, and shapes on the center canvas.",
        "Properties, Layers, and Media are in the inspector on the right. Use Minimal at the bottom for a slide-prep layout.",
    ),
    (
        "Present or teach",
        "Use Present in the corner toolbar to start at the current slide. Its arrow menu also offers From beginning.",
        "On a second display, the audience sees the slide while your presenter display shows notes and the next slide. Teaching Mode opens the workspace for live annotation and recording.",
    ),
    (
        "Write and generate narration",
        "Write speaker notes in the Narration panel. Choose a voice (Echo is the default) and click Generate narration.",
        "Use my voice accepts your own WAV sample for English Chatterbox narration. Record my voice records your performance directly.",
    ),
    (
        "Record and edit timing",
        "Record captures the screen, microphone, or camera you select. Use the teleprompter to read your script while recording.",
        "Use the timeline to move and trim clips, place the playhead, and read the timing of audio and visual layers.",
    ),
    (
        "Illustrate and check the lecture",
        "Insert supports equations and scientific drawings. Animate controls slide fades and layer motion. AI Studio helps draft scripts and produce a narrated lecture.",
        "Use Review to check quality, inspect chapters, or recover a saved version. Settings contains device and local model setup.",
    ),
    (
        "Export and return to the tour",
        "Use Publish to export an MP4, slides, or captions. Keep the project folder if you want to edit the lecture later.",
        "Open Help → First-time tour to revisit these steps, or open Tutorial and command guide to look up a specific tool.",
    ),
]


def open_tour(w):
    from .welcome import prefs

    wizard = QWizard(w)
    wizard.setWindowTitle("SlideStudio first-time tour")
    wizard.setButtonText(QWizard.CancelButton, "Close tour")
    wizard.resize(570, 360)
    for title, *paragraphs in TOUR:
        page = QWizardPage()
        page.setTitle(title)
        layout = QVBoxLayout(page)
        for paragraph in paragraphs:
            label = QLabel(paragraph)
            label.setWordWrap(True)
            label.setTextFormat(Qt.PlainText)
            layout.addWidget(label)
        layout.addStretch()
        wizard.addPage(page)
    prefs().setValue("firstTourSeen", True)
    wizard.exec()
    wizard.deleteLater()


def install(w):
    app = QApplication.instance()
    if not hasattr(app, "slide_hints"):
        app.slide_hints = Hover(app)
        app.focusChanged.connect(app.slide_hints.dialog_focus)
    # Restrict event handling to controls. Avoid filtering video and paint events
    # application-wide while previewing a lecture.
    w.menuBar().installEventFilter(app.slide_hints)
    for tabs in w.findChildren(QTabBar):
        tabs.installEventFilter(app.slide_hints)
    tour = w.help_menu.addAction("First-time tour", lambda: open_tour(w))
    w.commands[tour.text()] = tour
    command = w.help_menu.addAction(
        "Tutorial and command guide", lambda: open_guide(w), "Shift+F1"
    )
    w.addAction(command)
    w.commands[command.text()] = command
    for menu in w.findChildren(QMenu):
        menu_tips(menu)
    for b in w.findChildren(QAbstractButton):
        tip = button_tip(b, w)
        if tip:
            b.setToolTip(tip)
            b.setAccessibleDescription(tip.splitlines()[-1])
    for control in (
        w.narrator.voice,
        w.narrator.script,
        w.slider,
        w.thumb_size,
        w.nav,
        w.formatbar.family,
        w.formatbar.size,
        w.formatbar.spacing,
    ):
        if text := help_text(control.accessibleName()):
            control.setToolTip(text)
    w.theme_button.toggled.connect(lambda: _refresh(w.theme_button, w))
    w.compact_button.toggled.connect(lambda: _refresh(w.compact_button, w))


def _refresh(button, w):
    button.setToolTip(button_tip(button, w))
