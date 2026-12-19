from pathlib import Path
import os, shutil, hashlib
from PySide6.QtGui import QIcon
from PySide6.QtCore import QSettings, Qt, QSize
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QVBoxLayout,
    QPushButton,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QLineEdit,
    QAbstractItemView,
)
from . import persistence as db
from .design import icon


def prefs():
    return QSettings(str(db.home() / "interface.ini"), QSettings.IniFormat)


def thumbnail(p):
    return db.home() / "previews" / (hashlib.sha256(p.encode()).hexdigest() + ".png")


def remember(root, w=None):
    s = prefs()
    p = str(root.resolve())
    old = s.value("recent", [], type=list)
    recent = [p] + [i for i in old if i != p][:19]
    s.setValue("recent", recent)
    try:
        for stale in set(old) - set(recent) - set(s.value("pins", [], type=list)):
            thumbnail(stale).unlink(missing_ok=True)
        if w and w.nav.count():
            dest = thumbnail(p)
            dest.parent.mkdir(exist_ok=True, parents=True)
            w.nav.item(0).icon().pixmap(144, 81).save(str(dest))
    except OSError:
        pass


def samples():
    base = (
        Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
        / "slidestudio"
    )
    for name, title in [
        ("signal-example", "Reading an EEG"),
        ("beamer-example", "Beamer lecture"),
    ]:
        for folder in (Path(__file__).resolve().parents[2] / name, base / name):
            if (folder / "manifest.json").is_file() and (folder / "assets").is_dir():
                yield title, folder
                break


def example(w, folder):
    if not w.confirm():
        return
    try:
        d = db.read(folder / "manifest.json")
        root = db.draft()
        db.prepare(root)
        for a in d["assets"].values():
            shutil.copyfile(folder / a["path"], root / a["path"])
        w.reset(d, root, False)
        w.dirty = True
    except Exception as exc:
        w.error(exc)


def template(w, science, discipline=None):
    from .domain import project, slide, layer

    if not w.confirm():
        return
    data = project()
    data["slides"] = []
    data["title"] = "Research talk" if science else "Course lecture"
    titles = (
        ["Research question", "Methods", "Results", "Discussion"]
        if science
        else ["Lecture title", "Learning objectives", "Worked example", "Key takeaways"]
    )
    bg, fg, accent = (
        ("#122542", "#f0f7ff", "#51e6cd")
        if science
        else ("#f6f8ff", "#152648", "#385ad9")
    )
    if discipline == "Neuroscience":
        data["title"] = "Neuroscience"
        titles = [
            "Neural signals",
            "Electrode montage",
            "Signal processing",
            "Interpretation",
        ]
        bg, fg, accent = "#102c35", "#efffff", "#5fe1bd"
    if discipline == "Engineering":
        data["title"] = "Engineering"
        titles = ["Design challenge", "System model", "Simulation", "Validation"]
        bg, fg, accent = "#161e3b", "#ffffff", "#ffbd58"
    for i, title in enumerate(titles):
        s = slide()
        s.update(
            title=title,
            bg=bg,
            layers=[
                dict(
                    layer(text=f"{data['title'].upper()}     /     {i + 1:02d}"),
                    color=accent,
                    y=94,
                    size=36,
                    h=80,
                ),
                dict(layer("Rectangle", "Accent"), color=accent, y=212, w=150, h=10),
                dict(layer(text=title), color=fg, y=335, size=96, h=170),
                dict(
                    layer(text="Add your main point here"),
                    color=fg,
                    y=560,
                    size=54,
                    h=180,
                ),
            ],
        )
        data["slides"].append(s)
    w.reset(data, db.draft(), False)
    w.dirty = True


class Start(QDialog):
    def __init__(self, w, *, embedded=False):
        super().__init__(w)
        self.embedded = embedded
        if embedded:
            self.setWindowFlags(Qt.Widget)
        self.editor = w
        self.setWindowTitle("SlideStudio Professional • Start")
        self.resize(880, 560)
        self.settings = prefs()
        self.pins = self.settings.value("pins", [], type=list)
        self.recent = self.settings.value("recent", [], type=list)
        accent = "#eeeeee" if w.dark else "#2857d3"
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 22)
        outer.setSpacing(14)

        def heading(text, size, color=accent):
            h = QLabel(text)
            h.setStyleSheet(f"font-weight:bold;font-size:{size}px;color:{color}")
            return h

        top = QHBoxLayout()
        top.addWidget(heading("SLIDESTUDIO    /    PROFESSIONAL     2.2.0", 13))
        top.addStretch()
        outer.addLayout(top)

        def action(layout, title, fn, key=None, *, close=True, opens_project=False):
            b = QPushButton(title)
            b.setAutoDefault(False)
            if key:
                b.setIcon(icon(key, accent))
                b.setIconSize(QSize(23, 23))
                b.setMinimumHeight(46)

            def go():
                if opens_project:
                    self.open_in_editor(fn)
                else:
                    if close and not self.embedded:
                        self.accept()
                    fn()

            b.clicked.connect(go)
            layout.addWidget(b)
            return b

        from .starter import open_sample
        action(
            top, "Open starter project  •  15 s", lambda: open_sample(w),
            opens_project=True,
        ).setObjectName("primary")
        if not embedded:
            action(top, "Back to editor", self.reject)
        outer.addWidget(
            heading("Start a lecture", 30, "#ffffff" if w.dark else "#13284e")
        )
        row = QHBoxLayout()
        outer.addLayout(row)
        action(row, "  New lecture", w.new, "add", opens_project=True)
        action(
            row, "  Open PowerPoint or PDF", w.commands["Open deck"].trigger,
            "deck", opens_project=True,
        )
        action(row, "  Open project", w.open_project, "folder", opens_project=True)
        if not embedded:
            action(row, "  Record", w.commands["● Record"].trigger, "video")
        body = QHBoxLayout()
        body.setSpacing(22)
        outer.addLayout(body, 1)
        left = QVBoxLayout()
        right = QVBoxLayout()
        body.addLayout(left, 2)
        body.addLayout(right, 1)
        left.addWidget(heading("Recent projects", 16))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a project by folder name or path")
        self.search.setClearButtonEnabled(True)
        left.addWidget(self.search)
        self.items = QListWidget()
        self.items.setIconSize(QSize(96, 54))
        self.items.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.items.setTextElideMode(Qt.ElideMiddle)
        self.items.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        left.addWidget(self.items)
        self.empty = QLabel("Open or save a project to see it here.")
        self.empty.setAlignment(Qt.AlignCenter)
        left.addWidget(self.empty, 1)
        self.items.itemActivated.connect(lambda _: self.open_selected())
        self.search.textChanged.connect(self.refresh)
        bar = QHBoxLayout()
        left.addLayout(bar)
        self.pin = action(bar, "Pin", self.pin_selected, close=False)
        self.remove = action(bar, "Remove from list", self.forget, close=False)
        bar.addStretch()
        self.open = action(bar, "Open", self.open_selected, close=False)
        self.open.setObjectName("primary")
        self.items.currentRowChanged.connect(self.update_buttons)
        right.addWidget(heading("Start from a template", 16))
        action(right, "  Course lecture", lambda: template(w, False), "deck", opens_project=True)
        action(right, "  Research talk", lambda: template(w, True), "deck", opens_project=True)
        for name in ("Neuroscience", "Engineering"):
            action(
                right, "  " + name, lambda n=name: template(w, False, n),
                "deck", opens_project=True,
            )
        available = list(samples())
        if available:
            right.addWidget(heading("Try an example", 16))
            for title, folder in available:
                action(
                    right, "  " + title, lambda f=folder: example(w, f),
                    "play", opens_project=True,
                )
            hint = QLabel("Examples open as editable copies.")
            hint.setWordWrap(True)
            right.addWidget(hint)
        right.addStretch()
        right.addWidget(heading("Resources", 16))
        action(right, "Quick start    F1", lambda: self.guide())
        action(right, "Recover drafts", w.commands["Recover"].trigger, opens_project=True)
        if not embedded:
            action(right, "Local AI models", w.commands["Models"].trigger)
        self.refresh()

    def reject(self):
        if not self.embedded:
            super().reject()

    def guide(self):
        from .professional import quick_start

        quick_start(self.editor)

    def current(self):
        i = self.items.currentItem()
        return i.data(Qt.UserRole) if i else None

    def update_buttons(self):
        p = self.current()
        self.pin.setText("Unpin" if p in self.pins else "Pin")
        for b in [self.pin, self.remove, self.open]:
            b.setEnabled(bool(p))

    def refresh(self):
        old = self.current()
        self.items.clear()
        for p in dict.fromkeys(self.pins + self.recent):
            if self.search.text().casefold() not in p.casefold():
                continue
            status = "Unavailable"
            root = Path(p)
            try:
                data = db.read(root / "manifest.json")
                slides = data["slides"]
                count = sum(
                    any(o.get("narration") for o in s["layers"]) for s in slides
                )
                status = f"{count}/{len(slides)} narrated    •    {sum(s['frames'] for s in slides) / 30:.0f} s"
                if (root / "lecture.mp4").is_file():
                    status += "    •    MP4"
                if db.marker(root).exists():
                    status += "    •    Recovery"
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                pass
            item = QListWidgetItem(
                QIcon(str(thumbnail(p)))
                if thumbnail(p).exists()
                else icon("folder", "#779af3"),
                ("★   " if p in self.pins else "")
                + Path(p).name
                + "    •    "
                + status
                + "\n"
                + p,
            )
            item.setToolTip(p)
            item.setData(Qt.UserRole, p)
            self.items.addItem(item)
            if old == p:
                self.items.setCurrentItem(item)
        if self.items.currentRow() < 0:
            self.items.setCurrentRow(0)
        self.empty.setText(
            "No matching projects"
            if self.search.text()
            else "Open or save a project to see it here."
        )
        self.empty.setVisible(not self.items.count())
        self.items.setVisible(bool(self.items.count()))
        self.update_buttons()

    def pin_selected(self):
        p = self.current()
        if not p:
            return
        if p in self.pins:
            self.pins.remove(p)
        else:
            self.pins.insert(0, p)
        self.settings.setValue("pins", self.pins)
        self.refresh()

    def forget(self):
        p = self.current()
        if not p:
            return
        try:
            thumbnail(p).unlink(missing_ok=True)
        except OSError:
            pass
        for k, items in [("pins", self.pins), ("recent", self.recent)]:
            if p in items:
                items.remove(p)
                self.settings.setValue(k, items)
        self.refresh()

    def open_in_editor(self, action):
        previous = self.editor.data
        action()
        if not self.embedded and self.editor.data is not previous:
            self.accept()

    def open_selected(self):
        p = self.current()
        if p:
            self.open_in_editor(lambda: self.editor.open_path(Path(p) / "manifest.json"))


def show_start(w):
    w.stop()
    d = Start(w)
    d.exec()
    d.deleteLater()
