"""Shared commands, grouped ribbon, selection inspectors and workspace presets."""

from pathlib import Path
from subprocess import SubprocessError

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QFont, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QMenu,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import clipboard_ui as clipboard
from . import domain, media, shape_format, slide_io
from . import persistence as db
from .design import Tool, icon, lookup, short

# Groups are lists of existing command names, shared with menus and command search.
PAGES = {
    "Home": [
        ("Slide show", "Open deck|Present"),
        ("Clipboard", "Paste|Cut|Copy"),
        ("Slides", "New slide|Layout|Duplicate|↑|↓"),
        ("Insert", "Text|Image|Video slide"),
        ("Arrange", "Align|Layers"),
        ("History", "Undo|Redo"),
    ],
    "Insert": [
        ("Slides", "New slide|Import slides|Open deck|Slide numbers…"),
        ("Science", "Scientific Drawing|AI Diagram|Equation Library"),
        ("Objects", "Text|Rectangle|Ellipse|Image"),
        ("Media", "Import|Video slide|Media"),
        (
            "Mathematics",
            "Insert or edit equation…|LaTeX|Ink to LaTeX|Science lab|Create Manim slide…",
        ),
    ],
    "Narrate": [
        ("Script", "Script|Draft scripts|Read equation|Restore script"),
        ("Voice", "Voice Studio|Voice settings|Preview voice|Narrate|Retake sentence|Pointer targets"),
        ("Batch", "Narrate all slides with scripts…|Produce lecture"),
        ("Captions", "Whisper captions for selected clip"),
    ],
    "Record": [
        ("Capture", "Teaching Mode|● Record|Record from start of slide…|Presenter"),
        ("Sources", "Import|Video slide|Media"),
        ("System", "Test X11|Test Wayland|Diagnostics"),
    ],
    "Edit": [
        ("Playback", "Play / pause|Play through|Marker|Jump to marker"),
        ("Clips", "Split|Ripple delete|Link|Unlink|Speed|Freeze|Clip settings"),
        ("Sound", "Smart Audio|Detach audio|Audio mixer|Transcript cuts|Enhance voice"),
        ("Selection", "Delete layer"),
    ],
    "Animate": [
        ("Drawing", "Ink Replay"),
        (
            "Motion",
            "Set or remove animation…|Suggest animation…|Science lab|Create Manim slide…",
        ),
        ("Keyframes", "Set keyframe|Clear keys|Clip settings"),
        ("Transitions", "Slide fade|Crossfade"),
    ],
    "Review": [
        ("Check", "Quality check|Instructor drafts|Chapters"),
        ("History", "Versions|Recover|Project tools|Save as"),
        ("System", "Performance|Diagnostics|Models"),
    ],
    "Publish": [
        ("Production", "Publishing center|Lecture Director|Produce lecture|Courses"),
        (
            "Delivery",
            "Export MP4|Export queue|Export SRT|Slides PDF|Slides PPTX|Slide PNG",
        ),
        ("Inspect", "Quality check|Performance"),
    ],
    "Design": [
        ("Slide", "Layout|Slide design|Background|Slide fade"),
        ("Arrange", "Layers|Align|Raise|Lower"),
        ("Style", "Color|Copy style|Apply style"),
    ],
    "AI Studio": [
        ("Lecture", "Lecture Director|AI Studio|Teaching assistant|Draft scripts"),
        ("Science", "Science lab|Create Manim slide…|Read equation"),
        ("Speech", "Voice Studio|Whisper captions for selected clip|Trim silence"),
        ("Offline", "Models"),
    ],
    "View": [
        ("Slide show", "Present from start|Present"),
        (
            "Workspace",
            "Presentation|Video editing|Narration|Recording|Scientific|AI production",
        ),
        ("Canvas", "Fit|Center slide|Grid|Rulers"),
        ("Panels", "Layers|Media|Properties|Reset panels"),
    ],
}
CONTEXT = {
    "Text": [
        ("Typeface", "Font|Bold|Italic|Underline|Color"),
        ("Paragraph", "Left|Center|Right|Bullets"),
        ("Arrange", "Align|Raise|Lower|Properties"),
    ],
    "Video": [
        ("Source", "Replace|Speed|Detach audio|Mute"),
        ("Timing", "Split|Freeze|Clip settings|Crossfade"),
        ("Position", "Align|Properties|Set keyframe"),
    ],
    "Audio": [
        ("Mix", "Audio mixer|Mute|Solo|Show waveform"),
        (
            "Process",
            "Smart Audio|Enhance voice|Trim silence|Reduce background noise|Transcript cuts",
        ),
        ("Edit", "Split|Speed|Clip settings"),
    ],
    "Equation": [
        ("Source", "Equation Library|Edit equation|Copy formula|Read equation"),
        ("Layout", "Align|Raise|Lower|Properties"),
        ("Illustrate", "Science lab|Create Manim slide…"),
    ],
    "Picture": [
        ("Source", "Replace|Crop|Reset crop"),
        ("Position", "Align|Raise|Lower|Properties"),
        ("Animation", "Set keyframe|Clip settings"),
    ],
    "Shape": [
        ("Plot", "Scientific Drawing"),
        ("Appearance", "|".join(shape_format.ACTIONS)),
        ("Style", "Copy style|Apply style"),
        ("Arrange", "Align|Raise|Lower|Properties"),
        ("Timing", "Clip settings|Set keyframe"),
    ],
    "Slide": [
        ("Slide", "New slide|Layout|Background|Slide design"),
        ("Content", "Text|Image|Video slide|Import slides"),
    ],
}
PRESETS = {
    "Presentation": ("Home", 1, False),
    "Video editing": ("Edit", 3, True),
    "Narration": ("Narrate", 0, True),
    "Recording": ("Record", 0, False),
    "Scientific": ("Insert", 1, False),
    "AI production": ("AI Studio", 0, True),
}


def kind(o):
    if not o:
        return "Slide"
    if o.get("formula"):
        return "Equation"
    return {"Image": "Picture", "Text": "Text", "Video": "Video", "Audio": "Audio"}.get(
        o["kind"], "Shape"
    )


def bar(parent):
    row = QHBoxLayout(parent)
    row.setContentsMargins(3, 0, 3, 0)
    row.setSpacing(3)
    return row


def button(title, fn):
    b = QPushButton(title)
    b.clicked.connect(lambda: fn())
    return b


def edit(w, **changes):
    if not w.obj or w.obj["locked"]:
        return
    w.before()
    if "text" in changes:
        w.obj.pop("runs", None)
    w.obj.update(changes)
    w.redraw()


def align(w):
    items = [o for o in w.handles.objects() if not o["locked"] and not o.get("keys")]
    if not items:
        return w.statusBar().showMessage("Select unlocked objects without keyframes")
    choices = [
        "Left",
        "Horizontal center",
        "Right",
        "Top",
        "Vertical center",
        "Bottom",
        "Distribute horizontally",
        "Distribute vertically",
        "Equal horizontal gaps",
        "Equal vertical gaps",
    ]
    choice, ok = QInputDialog.getItem(
        w, "Align objects", "Align selection to slide or distribute", choices, 0, False
    )
    if not ok:
        return
    i = choices.index(choice)
    x = i in (0, 1, 2, 6, 8)
    key, size, length = ("x", "w", 1920) if x else ("y", "h", 1080)
    if i >= 6 and len(items) < 3:
        return w.statusBar().showMessage("Shift-select at least three objects")
    w.before()
    if i < 6:
        for o in items:
            o[key] = round((length - o[size]) * (i % 3) / 2)
    elif i >= 8:
        items.sort(key=lambda o: o[key])
        space = (
            items[-1][key]
            + items[-1][size]
            - items[0][key]
            - sum(o[size] for o in items)
        )
        gap = space / (len(items) - 1)
        pos = items[0][key]
        for item in items:
            item[key] = round(pos)
            pos += item[size] + gap
    else:
        items.sort(key=lambda o: o[key] + o[size] / 2)
        centers = [o[key] + o[size] / 2 for o in items]
        for j, o in enumerate(items):
            o[key] = round(
                centers[0]
                + (centers[-1] - centers[0]) * j / (len(items) - 1)
                - o[size] / 2
            )
    w.redraw()
    w.handles.ids = {o["id"] for o in items}


def replace(w):
    o = w.obj
    if not o or o["locked"] or o["kind"] not in ("Image", "Video", "Audio"):
        return
    name = QFileDialog.getOpenFileName(w, "Replace source")[0]
    if not name:
        return
    try:
        from PySide6.QtGui import QImageReader

        if o["kind"] == "Image":
            if not QImageReader(name).canRead():
                raise ValueError("Choose an image")
            meta = {}
        else:
            meta = media.probe(Path(name))
            if not meta["width" if o["kind"] == "Video" else "audio"]:
                raise ValueError("Choose compatible media")
            if meta["frames"] < o["offset"] + o["length"]:
                raise ValueError("Choose a source long enough for this trim.")
        key = db.ingest(w.root, Path(name), w.data, meta)
        edit(w, asset=key, text=Path(name).name)
    except (OSError, ValueError, RuntimeError, KeyError, SubprocessError) as ex:
        w.error(str(ex))


def commands(w):
    from . import scientific_plot, equation_library, diagram_assistant, audio_review, slide_numbers
    from .smart_ink import replay
    from .teaching_mode import teach

    def show(index):
        w.right.show()
        w.right.raise_()
        w.inspector.setCurrentIndex(index)

    def font():
        o = w.obj
        if not o:
            return
        from PySide6.QtWidgets import QFontDialog

        ok, f = QFontDialog.getFont(QFont(o.get("family", "DejaVu Sans"), o["size"]), w)
        if ok:
            edit(
                w,
                family=f.family(),
                size=max(1, f.pointSize()),
                bold=f.bold(),
                italic=f.italic(),
                underline=f.underline(),
            )

    def bullets():
        if not w.obj:
            return
        lines = w.obj["text"].splitlines()
        clear = all(x.startswith("• ") for x in lines if x)
        edit(
            w,
            text="\n".join(
                (x.removeprefix("• ") if clear else "• " + x) if x else ""
                for x in lines
            ),
        )

    def style():
        if w.obj:
            w.brush = {
                k: v
                for k, v in w.obj.items()
                if k
                in (
                    "color",
                    "size",
                    "family",
                    "bold",
                    "italic",
                    "underline",
                    "align",
                    "spacing",
                )
            }

            if shape_format.supported(w.obj):
                w.brush.update(shape_format.style(w.obj))

    def crop():
        value, ok = QInputDialog.getInt(
            w,
            "Crop image",
            "Inset from each edge (%)",
            (w.obj or {}).get("crop", 0),
            0,
            45,
        )
        if ok:
            edit(w, crop=value)

    def layout():
        w.gallery.exec(w.mapToGlobal(w.rect().center()))

    from PySide6.QtWidgets import QApplication

    items = {
        "Paste": lambda: clipboard.paste(w),
        "Cut": lambda: clipboard.copy(w, cut=True),
        "Copy": lambda: clipboard.copy(w),
        "Layout": layout,
        "Import slides": lambda: slide_io.import_slides(w),
        "Slide numbers…": lambda: slide_numbers.show(w),
        "Video slide": lambda: w.add_media(True),
        "Slides PDF": lambda: slide_io.export_slides(w, ".pdf", False),
        "Slides PPTX": lambda: slide_io.export_slides(w, ".pptx", False),
        "Slide PNG": lambda: slide_io.export_slides(w, ".png", True),
        "Color": lambda: w.color(False),
        "Equation Library": lambda: equation_library.open_library(w),
        "Scientific Drawing": lambda: scientific_plot.open_plot(w),
        "AI Diagram": lambda: diagram_assistant.open_diagram(w),
        "Smart Audio": lambda: audio_review.review(w),
        "Teaching Mode": lambda: teach(w),
        "Ink Replay": lambda: replay(w),
        "Ink to LaTeX": lambda: w.drawing.convert(),
        "Background": lambda: w.color(True),
        "Raise": lambda: w.move(1),
        "Lower": lambda: w.move(-1),
        "Align": lambda: align(w),
        "Font": font,
        "Bullets": bullets,
        "Replace": lambda: replace(w),
        "Crop": crop,
        "Reset crop": lambda: edit(w, crop=0),
        "Edit equation": lambda: w.commands[
            "LaTeX" if (w.obj or {}).get("latex") else "Insert or edit equation…"
        ].trigger(),
        "Copy formula": lambda: QApplication.clipboard().setText(
            (w.obj or {}).get("formula", "")
        ),
        "Copy style": style,
        "Apply style": lambda: (
            edit(w, **w.brush) if getattr(w, "brush", None) else None
        ),
        "Fit": lambda: w.canvas.zoom_to(100),
        "Center slide": w.canvas.center_view,
        "Reset panels": lambda: w.baseline_action.trigger(),
    }
    for index, name in enumerate(["Script", "Properties", "Layers", "Media"]):
        items[name] = lambda i=index: show(i)
    for name in PRESETS:
        items[name] = lambda n=name: preset(w, n)
    for name in ("Left", "Center", "Right"):
        items[name] = lambda n=name: edit(w, align=n)
    for name in ("Bold", "Italic", "Underline"):
        key = name.lower()
        items[name] = lambda k=key: edit(
            w, **{k: not (w.obj or {}).get(k, k == "bold")}
        )
    for name in ("Grid", "Rulers"):
        key = name.lower()
        items[name] = lambda k=key: overlay(w, k)
    for name in shape_format.ACTIONS:
        items[name] = lambda n=name: shape_format.apply(w, n)
    for name, fn in items.items():
        a = QAction(name, w)
        a.triggered.connect(lambda checked=False, f=fn: f())
        w.commands[name] = a
    lookup.update(
        {
            "Ink to LaTeX": "math",
            "Equation Library": "math",
            "Scientific Drawing": "sliders",
            "AI Diagram": "magic",
            "Smart Audio": "audio",
            "Teaching Mode": "deck",
            "Ink Replay": "play",
            "Shape Fill": "fill",
            "No Fill": "empty",
            "Outline Color": "box",
            "No Outline": "noline",
            "Line Width": "weight",
            "Cut": "split",
            "Copy": "copy",
            "Video slide": "video",
            "Media": "photo",
            "Font": "text",
            "Import slides": "folder",
            "Edit equation": "math",
            "Slides PPTX": "deck",
            "Slides PDF": "export",
            "Slide PNG": "photo",
            "Raise": "up",
            "Lower": "down",
            "Replace": "folder",
            "Fit": "box",
            "Center slide": "align",
            "Rulers": "sliders",
        }
    )
    short.update(
        {
            "Video slide": "Video slide",
            "Set or remove animation…": "Motion",
            "Whisper captions for selected clip": "Captions",
            "Record from start of slide…": "From start",
            "Insert or edit equation…": "Equation",
        }
    )


def overlay(w, key):
    setattr(w.canvas, key, not getattr(w.canvas, key, False))
    w.canvas.update()


def preset(w, name):
    tab, index, timeline = PRESETS[name]
    w.ribbon.setCurrentIndex(list(PAGES).index(tab))
    w.layouts.setCurrentText(name)
    w.left.show()
    w.right.show()
    w.inspector.setCurrentIndex(index)
    w.timeline_dock.setVisible(timeline)
    if timeline:
        w.resizeDocks(
            [w.timeline_dock],
            [int(w.height() * (0.36 if name == "Video editing" else 0.24))],
            Qt.Vertical,
        )
    w.statusBar().showMessage(name + " workspace")


def page(w, groups):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    host = QWidget()
    row = bar(host)
    for title, labels in groups:
        if groups is PAGES["Home"] and title == "Insert":
            from .formatting import FormatBar

            w.formatbar = FormatBar(w)
            row.addWidget(w.formatbar)
        box = QWidget()
        stack = QVBoxLayout(box)
        stack.setContentsMargins(3, 0, 3, 1)
        stack.setSpacing(0)
        buttons = QHBoxLayout()
        buttons.setSpacing(1)
        stack.addLayout(buttons)
        for label in labels.split("|"):
            a = w.commands[label]
            b = Tool(label)
            b.recolor(w.dark)
            b.setFixedHeight(52)
            b.setToolTip(label + "  " + a.shortcut().toString())
            b.setAccessibleName(label)
            b.clicked.connect(a.trigger)
            buttons.addWidget(b)
        group = QLabel(title.upper())
        group.setObjectName("groupName")
        group.setAlignment(Qt.AlignCenter)
        stack.addWidget(group)
        row.addWidget(box)
        separator = QFrame()
        separator.setFrameShape(QFrame.VLine)
        separator.setFixedHeight(49)
        row.addWidget(separator)
    row.addStretch()
    scroll.setWidget(host)
    return scroll


def build(w):
    commands(w)
    w.pages = {}
    for title, groups in PAGES.items():
        w.ribbon.addTab(title)
        w.tools.addWidget(page(w, groups))
    w.context_index = w.ribbon.addTab("Slide")
    for name, groups in CONTEXT.items():
        w.pages[name] = page(w, groups)
        w.pages[name].hide()
        w.pages[name].setParent(w.tools)
    w.tools.addWidget(w.pages["Slide"])
    w.context_kind = "Slide"

    def switch(i):
        w.tools.setCurrentIndex(i)
        if not w.pin.isChecked():
            if (
                w.ribbon.tabText(i) in ("Insert", "Edit", "Animate", "Design")
                or i == w.context_index
            ):
                w.inspector.setCurrentIndex(1)
            elif w.ribbon.tabText(i) in ("Home", "Narrate", "Record"):
                w.inspector.setCurrentIndex(0)

    w.ribbon.currentChanged.connect(switch)


class Navigator(QListWidget):
    def startDrag(self, actions):
        from PySide6.QtCore import QMimeData
        from PySide6.QtGui import QDrag

        drag = QDrag(self)
        mime = QMimeData()
        mime.setData("application/x-slidestudio-pages", b"move")
        drag.setMimeData(mime)
        drag.exec(Qt.MoveAction)

    def mimeTypes(self):
        return ["application/x-slidestudio-pages"]

    def dragEnterEvent(self, e):
        if e.source() is self:
            e.setDropAction(Qt.MoveAction)
            e.accept()
        else:
            e.ignore()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, e):
        if e.source() is not self:
            return
        w = self.window_editor
        pos = e.position().toPoint()
        item = self.itemAt(pos)
        target = len(w.slides)
        if item:
            r = self.visualItemRect(item)
            after = (
                pos.x() > r.center().x()
                if self.viewMode() == QListView.IconMode
                else pos.y() > r.center().y()
            )
            target = self.row(item) + int(after)
        rows = clipboard.page_rows(w)
        moved = [w.slides[i] for i in rows]
        target -= sum(i < target for i in rows)
        w.before()
        for i in reversed(rows):
            del w.slides[i]
        w.slides[target:target] = moved
        w.i = target
        w.refresh()
        e.acceptProposedAction()


def reorder(w, target):
    if 0 <= target < len(w.slides) and target != w.i:
        w.before()
        w.slides.insert(target, w.slides.pop(w.i))
        w.i = target
        w.refresh()


def navigation(w):
    nav = w.nav
    container = QWidget()
    v = QVBoxLayout(container)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(3)
    row = QHBoxLayout()
    w.views = QComboBox()
    w.views.addItems(["Thumbnails", "Grid", "Outline"])
    row.addWidget(w.views)
    w.filter_slides = QLineEdit()
    w.filter_slides.setPlaceholderText("Find slide")
    row.addWidget(w.filter_slides, 1)
    v.addLayout(row)
    v.addWidget(nav)
    w.left.setWidget(container)
    nav.window_editor = w
    nav.setMinimumWidth(200)
    nav.setDragDropMode(QAbstractItemView.InternalMove)
    nav.setDefaultDropAction(Qt.MoveAction)

    w.thumb_size = QSlider(Qt.Horizontal)
    w.thumb_size.setRange(72, 184)
    w.thumb_size.setValue(w.workspace.value("thumbnailSize", 106, type=int))
    w.thumb_size.setAccessibleName("Thumbnail width")
    sizes = QHBoxLayout()
    sizes.addWidget(QLabel("Size"))
    sizes.addWidget(w.thumb_size)
    v.addLayout(sizes)

    def display():
        width = w.thumb_size.value()
        w.workspace.setValue("thumbnailSize", width)
        w.thumb_size.setEnabled(w.views.currentIndex() != 2)
        i = w.views.currentIndex()
        nav.setViewMode(QListView.IconMode if i == 1 else QListView.ListMode)
        nav.setMovement(QListView.Static)
        nav.setSelectionMode(QAbstractItemView.ExtendedSelection)
        nav.setDragEnabled(True)
        nav.setAcceptDrops(True)
        nav.setDropIndicatorShown(True)
        nav.setResizeMode(QListView.Adjust)
        nav.setGridSize(
            QSize(width + 10, round(width * 9 / 16) + 66) if i == 1 else QSize()
        )
        # A zero-sized selected icon makes Qt paint on a null pixmap.
        nav.setIconSize(
            [
                QSize(width, round(width * 9 / 16)),
                QSize(width, round(width * 9 / 16)),
                QSize(1, 1),
            ][i]
        )
        nav.setWordWrap(True)
        nav.setWrapping(i == 1)
        nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        nav.doItemsLayout()

    w.thumb_size.valueChanged.connect(display)
    w.views.currentIndexChanged.connect(display)
    display()
    w.filter_slides.textChanged.connect(lambda: filter_slides(w))


def filter_slides(w):
    text = w.filter_slides.text().casefold()
    for i in range(w.nav.count()):
        w.nav.item(i).setHidden(text not in w.nav.item(i).text().casefold())


def browser(w, assets):
    panel = QWidget()
    v = QVBoxLayout(panel)
    search = QLineEdit()
    search.setPlaceholderText("Search media" if assets else "Search this slide")
    v.addWidget(search)
    from .media_bin import MediaBin, place

    items = MediaBin(w) if assets else QListWidget()
    items.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    v.addWidget(items)

    def find():
        for j in range(items.count()):
            o = items.item(j)
            o.setHidden(search.text().casefold() not in o.text().casefold())

        if assets:
            items.previews()

    search.textChanged.connect(find)
    items.filter_rows = find
    if assets:
        w.library = items

        def insert():
            if not items.currentItem():
                return
            if not items.currentItem().isHidden():
                place(w, items.currentItem().data(Qt.UserRole))

        items.itemDoubleClicked.connect(lambda _: insert())
        v.addWidget(button("Insert on slide", insert))
        row = QHBoxLayout()
        row.addWidget(button("Import image", w.import_image))
        row.addWidget(button("Video / audio", w.add_media))
        v.addLayout(row)
    else:
        w.layer_list = items

        def choose(o):
            i = o.data(Qt.UserRole)
            w.tracks.setCurrentRow(i)
            if not active_time(w, w.obj):
                w.seek(w.obj["start"])

        items.itemClicked.connect(choose)
        for pair in [
            [
                ("Show / hide", lambda: toggle(w, "hidden")),
                ("Lock / unlock", lambda: toggle(w, "locked")),
            ],
            [("Raise", lambda: w.move(1)), ("Lower", lambda: w.move(-1))],
        ]:
            row = QHBoxLayout()
            for label, fn in pair:
                row.addWidget(button(label, fn))
            v.addLayout(row)
    return panel


def active_time(w, o):
    return o and o["start"] <= w.t < o["start"] + o["length"]


def toggle(w, key):
    if w.obj and (key == "locked" or not w.obj["locked"]):
        w.before()
        w.obj[key] = not w.obj[key]
        w.redraw()


def refresh(w):
    if not hasattr(w, "library"):
        return
    filter_slides(w)
    if w.inspector.currentIndex() == 3:
        selected = w.library.currentRow()
        w.library.clear()
        for key, a in w.data["assets"].items():
            item = QListWidgetItem(a["name"])
            item.setData(Qt.UserRole, key)
            item.setToolTip(a["name"] + " • " + a["path"])
            if "frames" in a:
                item.setText(a["name"] + f"\n{a['frames'] / 30:.1f} seconds")
                item.setIcon(icon("video" if a.get("width") else "audio", "#58bda6"))
            else:
                item.setIcon(icon("photo", "#5888db"))
            w.library.addItem(item)
        w.library.setCurrentRow(max(0, selected))
        w.library.filter_rows()
    if w.inspector.currentIndex() == 2:
        w.layer_list.clear()
        for i in reversed(range(len(w.layers))):
            o = w.layers[i]
            name = o["text"].replace("\n", " ")[:38]
            state = ("  •  Locked" if o["locked"] else "") + (
                "  •  Hidden" if o["hidden"] else ""
            )
            item = QListWidgetItem(f"{name}\n{kind(o)}{state}")
            item.setData(Qt.UserRole, i)
            w.layer_list.addItem(item)
        w.layer_list.filter_rows()
    sync(w)


def sync(w):
    if not getattr(w, "workspace_ready", False):
        return
    w.formatbar.sync()
    o = w.obj
    k = kind(o)
    shape = shape_format.supported(o)
    w.props.setRowVisible(w.shape_panel, shape)
    for name in shape_format.ACTIONS:
        w.commands[name].setEnabled(
            shape and not o["locked"] and not (name == "No Outline" and o.get("no_fill"))
        )
    if k != w.context_kind:
        actual = w.tools.currentIndex()
        previous = w.pages[w.context_kind]
        previous.hide()
        w.tools.removeWidget(previous)
        w.tools.addWidget(w.pages[k])
        w.tools.setCurrentIndex(actual)
        w.ribbon.setTabText(w.context_index, k)
        w.context_kind = k
    if w.inspector.currentIndex() == 2:
        w.layer_list.setCurrentRow(len(w.layers) - 1 - w.index if o else -1)
    w.selection_name.setText(
        k.upper()
        + "   /   "
        + ((o or w.s).get("text", w.s["title"]).replace("\n", " ")[:22])
    )
    for key, field in w.fields.items():
        visible = key in ("frames", "title") or (
            o is not None
            and key
            not in (
                "size",
                "gain",
                "mute",
                "offset",
                "text",
                "rotation",
                "x",
                "y",
                "w",
                "h",
            )
        )
        if o:
            visible = (
                visible
                or (key in ("gain", "mute", "offset") and k in ("Audio", "Video"))
                or (key in ("rotation", "x", "y", "w", "h") and k != "Audio")
                or (key in ("size", "text") and k == "Text")
            )
        w.props.setRowVisible(field, bool(visible))
    w.info.setText(
        f"Slide {w.i + 1} / {len(w.slides)}    •    {k}    •    {w.s['frames'] / 30:g} s"
    )
    for name in (
        "Bold",
        "Italic",
        "Underline",
        "Left",
        "Center",
        "Right",
        "Bullets",
        "Font",
    ):
        w.commands[name].setEnabled(k == "Text" and not o["locked"])


def panels(w):
    navigation(w)
    w.inspector.addTab(browser(w, False), "Layers")
    w.inspector.addTab(browser(w, True), "Media")
    w.inspector.tabBar().setExpanding(False)
    w.inspector.setObjectName("inspector")
    w.inspector.tabBar().setStyleSheet("QTabBar::tab {font-size:12px;padding:7px 4px}")
    w.selection_name = QLabel()
    w.selection_name.setObjectName("heading")
    w.props.insertRow(0, w.selection_name)
    w.shape_panel = shape_format.inspector(w)
    w.inspector.currentChanged.connect(lambda: refresh(w))
    panel_switches(w)
    w.info = QLabel()
    w.statusBar().addPermanentWidget(w.info)
    zoom = QSlider(Qt.Horizontal)
    zoom.setFixedWidth(108)
    zoom.setRange(30, 300)
    zoom.setValue(100)
    for name, shortcut in (("Fit", "Ctrl+0"), ("Center slide", "Ctrl+Shift+0")):
        action = w.commands[name]
        action.setShortcut(shortcut)
        w.addAction(action)
    zoom.setToolTip("Slide zoom • Scroll over the slide or move this slider")
    w.canvas.zoom_slider = zoom
    w.zoom_label = button("Fit 100%", lambda: w.canvas.zoom_to(100))
    w.zoom_label.setToolTip("Fit and center the slide (Ctrl+0)")
    zoom.valueChanged.connect(w.canvas.zoom_to)
    w.statusBar().addPermanentWidget(zoom)
    w.statusBar().addPermanentWidget(w.zoom_label)
    presets = w.workspace_menu.addMenu("Workspace presets")
    for name in PRESETS:
        presets.addAction(w.commands[name])
    named = w.workspace_menu.addMenu("Custom layouts")

    def load(name):
        w.restoreState(w.workspace.value("saved/" + name))
        w.inspector.setCurrentIndex(w.workspace.value("pane/" + name, 0, type=int))
        w.views.setCurrentIndex(w.workspace.value("view/" + name, 0, type=int))

    def save():
        name, ok = QInputDialog.getText(w, "Save workspace", "Layout name")
        name = name.strip()
        if not ok or not name or "/" in name or chr(92) in name:
            return
        fresh = not w.workspace.contains("saved/" + name)
        w.workspace.setValue("saved/" + name, w.saveState())
        w.workspace.setValue("pane/" + name, w.inspector.currentIndex())
        w.workspace.setValue("view/" + name, w.views.currentIndex())
        if fresh:
            named.addAction(name, lambda: load(name))

    named.addAction("Save current layout as…", save)
    named.addSeparator()
    w.workspace.beginGroup("saved")
    names = w.workspace.childKeys()
    w.workspace.endGroup()
    for name in names:
        named.addAction(name, lambda checked=False, n=name: load(n))
    w.workspace_ready = True
    refresh(w)


def quick(w, head):
    for name in ("Project", "Save", "Undo", "Redo"):
        b = QToolButton()
        b.setIcon(icon(lookup[name], "#71ad99"))
        b.setToolTip(name)
        b.setAccessibleName(name)
        b.clicked.connect(w.commands[name].trigger)
        head.addWidget(b)

    present = QToolButton()
    present.setDefaultAction(w.commands["Present"])
    present.setIcon(icon("play", "#71ad99"))
    present.setAccessibleName("Present from current slide")
    present.setToolTip("Present from current slide (Shift+F5)")
    menu = QMenu(present)
    menu.addAction("From current slide", w.commands["Present"].trigger)
    menu.addAction("From beginning", w.commands["Present from start"].trigger)
    present.setMenu(menu)
    present.setPopupMode(QToolButton.MenuButtonPopup)
    head.addWidget(present)

    teaching = QToolButton()
    teaching.setDefaultAction(w.commands["Teaching Mode"])
    teaching.setIcon(icon("deck", "#71ad99"))
    teaching.setAccessibleName("Teaching Mode")
    head.addWidget(teaching)

    w.layouts = QComboBox()
    w.layouts.addItems(["Presets", *PRESETS])
    w.layouts.setMaximumWidth(135)
    w.layouts.textActivated.connect(lambda n: preset(w, n) if n in PRESETS else None)
    head.addWidget(w.layouts)


def inspect_selection(w):
    if hasattr(w, "pin") and not w.pin.isChecked():
        w.inspector.setCurrentIndex(1)


def panel_switches(w):
    for title, dock in [
        ("Slides", w.left),
        ("Timeline", w.timeline_dock),
        ("Inspector", w.right),
    ]:
        b = QToolButton()
        b.setText(title)
        b.setCheckable(True)
        b.setChecked(not dock.isHidden())
        b.setAccessibleName("Toggle " + title)
        b.setToolTip("Show or hide " + title.lower())
        b.clicked.connect(
            lambda checked=False, button=b, panel=dock: panel.setVisible(
                button.isChecked()
            )
        )
        dock.visibilityChanged.connect(b.setChecked)
        w.statusBar().addPermanentWidget(b)

    minimal = QToolButton()
    minimal.setText("Minimal")
    minimal.setCheckable(True)
    minimal.setAccessibleName("Minimal slide preparation")
    minimal.setToolTip("Focus on slide prep. Toggle again to restore your panels.")
    panels = (w.left, w.timeline_dock, w.right)
    previous = ()
    previous_tab = 0

    def toggle_minimal(enabled):
        nonlocal previous, previous_tab
        if enabled:
            previous = tuple(not panel.isHidden() for panel in panels)
            previous_tab = w.ribbon.currentIndex()
        w.ribbon.setCurrentIndex(0 if enabled else previous_tab)
        for panel, visible in zip(panels, (True, False, False) if enabled else previous):
            panel.setVisible(visible)

    minimal.toggled.connect(toggle_minimal)
    w.statusBar().addPermanentWidget(minimal)
