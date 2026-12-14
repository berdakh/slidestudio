"""Canvas, thumbnail and clipboard commands for the active project."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtCore import QMimeData, Qt, QPointF
from PySide6.QtGui import QImage, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QMenu
from . import persistence as db, slide_io
from .domain import layer, duplicate, uid
from .handles import active, evaluate, rect, transform, lens
from .slide_controls import InlineText

MIME = "application/x-slidestudio-selection"


def selected(w):
    return w.handles.objects() or ([w.obj] if w.obj else [])


def remove(w, items):
    if not items or any(o["locked"] for o in items):
        return
    ids = {o["id"] for o in items}
    w.before()
    w.layers[:] = [o for o in w.layers if o["id"] not in ids]
    w.refresh()


def page_rows(w):
    rows = sorted(
        w.nav.row(item) for item in w.nav.selectedItems() if not item.isHidden()
    )
    return rows or [w.i]


def batch(w, action):
    rows = page_rows(w)
    if action == "section":
        from PySide6.QtWidgets import QInputDialog

        value, ok = QInputDialog.getText(
            w, "Section", "Section name (empty removes it)", text=w.s.get("section", "")
        )
        if not ok:
            return
    w.before()
    if action == "duplicate":
        copies = [duplicate(w.slides[i]) for i in rows]
        w.i = rows[-1] + 1
        w.slides[w.i : w.i] = copies
    elif action == "remove":
        for i in reversed(rows):
            del w.slides[i]
        if not w.slides:
            from .domain import slide

            w.slides.append(slide())
        w.i = min(rows[0], len(w.slides) - 1)
    else:
        hide = not w.slides[rows[0]].get("omit")
        for i in rows:
            if action == "section":
                w.slides[i]["section"] = value.strip()
            else:
                w.slides[i]["omit"] = hide
    w.refresh()


def copy(w, page=False, cut=False):
    w.stop()
    items = selected(w)
    if not page and (not items or (cut and any(o["locked"] for o in items))):
        return
    token = uid().encode()
    mime = QMimeData()
    mime.setData(MIME, token)
    if page:
        mime.setText(w.s["title"])
    elif len(items) == 1 and items[0]["kind"] == "Image" and items[0]["asset"]:
        mime.setImageData(
            QImage(str(w.root / w.data["assets"][items[0]["asset"]]["path"]))
        )
    else:
        mime.setText("\n".join(o["text"] for o in items if o["kind"] == "Text"))
    w.clipboard_data = (
        token,
        w.data["id"],
        page,
        deepcopy([w.slides[i] for i in page_rows(w)] if page else items),
    )
    QApplication.clipboard().setMimeData(mime)
    if cut:
        if page:
            batch(w, "remove")
        else:
            remove(w, items)


def paste(w):
    w.stop()
    m = QApplication.clipboard().mimeData()
    if not m:
        return
    saved = getattr(w, "clipboard_data", None)
    source = w
    if m.hasFormat(MIME):
        for doc in getattr(w, "documents", [w]):
            candidate = getattr(doc, "clipboard_data", None)
            if (
                candidate
                and candidate[0] == bytes(m.data(MIME))
                and candidate[1] == doc.data["id"]
            ):
                source, saved = doc, candidate
                break
    if saved and bytes(m.data(MIME)) == saved[0] and saved[1] == source.data["id"]:
        _, _, page, items = saved
        pages = (
            [duplicate(s) for s in items]
            if page
            else [duplicate(dict(w.s, layers=items))]
        )
        objects = [o for s in pages for o in s["layers"]]
        staged = {"assets": {}}
        if source is not w:
            mapped = {}
            try:
                refs = dict(source.data, slides=pages)
                db.check_assets(source.root, refs)
                for o in objects:
                    key = o["asset"]
                    if not key:
                        continue
                    if key not in mapped:
                        a = source.data["assets"][key]
                        meta = {
                            k: v
                            for k, v in a.items()
                            if k not in ("name", "path", "sha256")
                        }
                        mapped[key] = db.ingest(
                            w.root, source.root / a["path"], staged, meta
                        )
                        staged["assets"][mapped[key]]["name"] = a["name"]
                    o["asset"] = mapped[key]
            except Exception as ex:
                return w.error(str(ex))
        if any(
            o["asset"]
            and o["asset"] not in w.data["assets"]
            and o["asset"] not in staged["assets"]
            for o in objects
        ):
            return w.error("The source media is unavailable. Copy the item again.")
        w.before()
        w.data["assets"].update(staged["assets"])
        if page:
            w.i += 1
            w.slides[w.i : w.i] = pages
        else:
            groups = {}
            for o in objects:
                if o.get("group"):
                    o["group"] = groups.setdefault(o["group"], uid())
                if o["kind"] in ("Text", "Rectangle", "Ellipse", "Image"):
                    for obj in [o, *o.get("keys", [])]:
                        if obj["x"] + obj["w"] + 24 <= 1920:
                            obj["x"] += 24
                        if obj["y"] + obj["h"] + 24 <= 1080:
                            obj["y"] += 24
                w.s["frames"] = max(w.s["frames"], o["start"] + o["length"])
                w.layers.append(o)
        w.refresh()
        return
    image = QApplication.clipboard().image() if m.hasImage() else QImage()
    if image.isNull() and m.hasUrls():
        for url in m.urls():
            if url.isLocalFile():
                image = QImage(url.toLocalFile())
                if not image.isNull():
                    break
    if not image.isNull():
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "Clipboard.png"
            if not image.save(str(p)):
                return w.error("Cannot save clipboard image.")
            size = image.size().scaled(1440, 810, Qt.KeepAspectRatio)
            key = db.ingest(w.root, p, w.data, {})
            w.insert(
                dict(
                    layer("Image", "Pasted image"),
                    asset=key,
                    w=max(1, size.width()),
                    h=max(1, size.height()),
                    x=(1920 - size.width()) // 2,
                    y=(1080 - size.height()) // 2,
                )
            )
    elif m.hasText() and m.text().strip():
        insert_text(w, m.text())
    else:
        w.statusBar().showMessage("Copy a slide, object, image or text first.", 4000)


def insert_text(w, text="Your text"):
    color = "#ffffff" if QColor(w.s["bg"]).lightness() < 128 else "#182848"
    w.insert(dict(layer(text=text), size=54, h=450, y=300, color=color))


def slides_menu(w, menu):
    menu.addAction("New slide", w.add_slide_button.click)
    menu.addMenu(w.slide_layouts)
    menu.addAction("Video on new slide…", lambda: w.add_media(True))
    menu.addAction("Import slides…", lambda: slide_io.import_slides(w))
    export = menu.addMenu("Export slides")
    for ext, label in ((".png", "PNG"), (".pptx", "PowerPoint"), (".pdf", "PDF")):
        export.addAction(
            "Current slide • " + label,
            lambda checked=False, e=ext: slide_io.export_slides(w, e, True),
        )
        if ext != ".png":
            export.addAction(
                "All slides • " + label,
                lambda checked=False, e=ext: slide_io.export_slides(w, e, False),
            )
    export.addAction("Video…", w.publish)


def context(w, page, pos):
    w.stop()
    parent = w.nav.viewport() if page else w.canvas
    if page:
        row = w.nav.indexAt(pos).row()
        if row >= 0 and not w.nav.item(row).isSelected():
            w.nav.setCurrentRow(row)
    else:
        point = (QPointF(pos) - w.canvas.origin) / w.canvas.scale
        for i in reversed(range(len(w.layers))):
            o = w.layers[i]
            if not active(o, w.t):
                continue
            v = evaluate(o, w.t)
            tr = transform(v, w.t) * lens(w, o)
            if rect(v).contains(tr.inverted()[0].map(point)):
                if o["id"] not in w.handles.ids:
                    w.tracks.setCurrentRow(i)
                break
        else:
            w.tracks.setCurrentRow(-1)
    menu = QMenu(parent)
    if page or w.obj:
        menu.addAction("Cut", lambda: copy(w, page, True)).setEnabled(
            page or not w.obj["locked"]
        )
        menu.addAction("Copy", lambda: copy(w, page))
    menu.addAction("Paste", lambda: paste(w))
    if page:
        menu.addAction("Set section…", lambda: batch(w, "section"))
        menu.addAction(
            "Include in full MP4"
            if w.slides[page_rows(w)[0]].get("omit")
            else "Skip in full MP4",
            lambda: batch(w, "omit"),
        )
        menu.addAction("Duplicate slide", lambda: batch(w, "duplicate"))
        menu.addAction("Delete slide", lambda: batch(w, "remove"))
    else:
        o = w.obj
        if o:
            from . import shape_format

            if shape_format.supported(o):
                menu.addSeparator()
                for name in shape_format.ACTIONS:
                    menu.addAction(w.commands[name])
                menu.addSeparator()
            if o["kind"] == "Text" and not o["locked"]:

                def edit():
                    v = evaluate(o, w.t)
                    r = (transform(v, w.t) * lens(w, o)).mapRect(rect(v))
                    r.moveTopLeft(w.canvas.origin + r.topLeft() * w.canvas.scale)
                    r.setSize(r.size() * w.canvas.scale)
                    w.canvas.editor = InlineText(w, o, r.toAlignedRect())

                menu.addAction("Edit text", edit)
            if o.get("formula"):
                menu.addAction(
                    "Edit equation…",
                    w.commands[
                        "LaTeX" if o.get("latex") else "Insert or edit equation…"
                    ].trigger,
                )
            if o["kind"] == "Video":
                menu.addAction("Detach audio", w.detach_audio)
            menu.addAction("Bring forward", lambda: w.move(1))
            menu.addAction("Send backward", lambda: w.move(-1))
            menu.addAction(
                "Delete selection", lambda: remove(w, selected(w))
            ).setEnabled(not o["locked"])
        menu.addSeparator()
        menu.addAction("Insert text box", lambda: insert_text(w))
        menu.addAction("Insert image…", w.import_image)
        menu.addAction("Video on this slide…", lambda: w.add_media(False))
        menu.addAction("Slide background…", lambda: w.color(True))
    menu.addSeparator()
    slides_menu(w, menu)
    from .tutorial import menu_tips

    menu_tips(menu)
    for submenu in menu.findChildren(QMenu):
        menu_tips(submenu)
    menu.exec(parent.mapToGlobal(pos))
    menu.deleteLater()


def setup(w):
    w.slide_layouts.setTitle("New slide with layout")
    w.canvas.setFocusPolicy(Qt.StrongFocus)
    for widget, page in ((w.canvas, False), (w.nav, True)):
        widget.setContextMenuPolicy(Qt.CustomContextMenu)
        widget.customContextMenuRequested.connect(
            lambda pos, p=page: context(w, p, pos)
        )
        for key, fn in (
            ("Ctrl+C", lambda p=page: copy(w, p)),
            ("Ctrl+X", lambda p=page: copy(w, p, True)),
            ("Ctrl+V", lambda: paste(w)),
        ):
            shortcut = QShortcut(QKeySequence(key), widget)
            shortcut.setContext(Qt.WidgetShortcut)
            shortcut.activated.connect(fn)
    file_menu = next(m for m in w.menus if m.title() == "File")
    file_menu.addSeparator()
    slides_menu(w, file_menu)
    from PySide6.QtWidgets import QWidget, QHBoxLayout, QToolButton, QDockWidget

    strip = w.corner_strip = QWidget(w.menuBar())
    row = QHBoxLayout(strip)
    row.setContentsMargins(0, 0, 6, 0)
    row.setSpacing(4)

    def tool(label):
        b = QToolButton()
        b.setText(label)
        b.setAccessibleName(label)
        row.addWidget(b)
        return b

    from .workspace import quick

    quick(w, row)
    new = tool("＋ New Slide")
    new.setMenu(w.gallery)
    new.setVisible(w.right.isHidden())
    w.right.visibilityChanged.connect(lambda visible:new.setVisible(not visible))
    new.setPopupMode(QToolButton.MenuButtonPopup)
    new.clicked.connect(w.add_slide_button.click)
    panels = tool("Panels")
    pm = QMenu(panels)
    panels.setMenu(pm)
    panels.setPopupMode(QToolButton.InstantPopup)
    for dock in w.findChildren(QDockWidget):
        pm.addAction(dock.toggleViewAction())
    compact = w.compact_button = tool("Tabs only")
    compact.setCheckable(True)
    w.ribbon_shortcut = QShortcut(QKeySequence("Ctrl+F1"), w, activated=compact.toggle)
    compact.setToolTip("Show or hide the command ribbon (Ctrl+F1)")

    def collapse(on):
        w.tools.setVisible(not on)
        compact.setText("Expand ribbon" if on else "Tabs only")
        w.workspace.setValue("compact", on)

    compact.toggled.connect(collapse)
    compact.setChecked(w.workspace.value("compact", False, type=bool))
    w.ribbon.tabBarDoubleClicked.connect(lambda i: compact.toggle())
    w.menuBar().setCornerWidget(strip, Qt.TopRightCorner)

    # Qt disables shortcuts owned only by hidden menus. Associate the same
    # actions with the window so Save, Undo and other bindings remain active.
    for menu in w.menuBar().findChildren(QMenu):
        for action in menu.actions():
            if action.shortcuts() and action not in w.actions():
                w.addAction(action)

    view = next(m for m in w.menus if m.title() == "View")
    view.addSeparator()
    menu_action = w.menu_toggle = view.addAction("Menu bar")
    menu_action.setCheckable(True)
    menu_action.setShortcut("Ctrl+Shift+M")
    w.addAction(menu_action)
    w.commands["Menu bar"] = menu_action
    button = w.menu_button = QToolButton()
    button.setDefaultAction(menu_action)
    button.setText("Menu")
    button.setAccessibleName("Toggle menu bar")
    button.setToolTip("Show or hide the top menu bar (Ctrl+Shift+M)")
    w.statusBar().insertPermanentWidget(0, button)

    def show_menu(visible):
        from PySide6.QtCore import QSignalBlocker

        w.workspace.setValue("menuVisible", visible)
        for doc in getattr(w, "documents", [w]):
            with QSignalBlocker(doc.menu_toggle):
                doc.menu_toggle.setChecked(visible)
            doc.menu_button.setChecked(visible)
            doc.menu_button.setText("Menu" if visible else "Show menu")
            doc.menuBar().setVisible(visible)

    menu_action.toggled.connect(show_menu)
    menu_action.setChecked(w.workspace.value("menuVisible", True, type=bool))
    if not menu_action.isChecked():
        show_menu(False)

    # The whole toolbar includes the tab names, branding and the command strip.
    # The dock's own action also follows layout restores and F11 focus mode.
    w.top.setWindowTitle("Ribbon")
    ribbon = w.full_ribbon = w.top.toggleViewAction()
    ribbon.setShortcut("Ctrl+Shift+R")
    view.addAction(ribbon)
    w.addAction(ribbon)
    w.commands["Ribbon"] = ribbon
    toggle = w.ribbon_button = QToolButton()
    toggle.setDefaultAction(ribbon)
    toggle.setAccessibleName("Toggle entire ribbon")
    toggle.setToolTip("Hide or show the entire ribbon (Ctrl+Shift+R)")
    w.statusBar().insertPermanentWidget(1, toggle)

    def sync_ribbon(visible):
        w.workspace.setValue("ribbonVisible", visible)
        for doc in w.documents:
            if doc is not w and not hasattr(doc, "prior_layout"):
                doc.top.setVisible(visible)

    ribbon.triggered.connect(sync_ribbon)

    def ribbon_visibility(visible):
        toggle.setText("Ribbon" if visible else "Show ribbon")
        compact.setVisible(visible)

    w.top.visibilityChanged.connect(ribbon_visibility)
    if w.workspace.contains("ribbonVisible"):
        w.top.setVisible(w.workspace.value("ribbonVisible", True, type=bool))
    ribbon_visibility(not w.top.isHidden())
