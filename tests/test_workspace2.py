"""Exercise real native controls across the supported selection and layout matrix."""

import pytest
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPushButton, QTabBar

from slidestudio import (
    clipboard_ui,
    documents,
    domain,
)
from slidestudio import persistence as db
from slidestudio import workspace as ws
from slidestudio.design import Tool
from slidestudio.slide_controls import InlineText
from slidestudio.studio import Studio
from slidestudio.welcome import Start


@pytest.fixture
def w(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    editor = Studio()
    editor.confirm = lambda: True
    editor.error = lambda e: pytest.fail(str(e))
    qtbot.addWidget(editor)
    editor.show()
    yield editor
    QApplication.clipboard().clear()


@pytest.mark.parametrize("tab", list(ws.PAGES))
@pytest.mark.parametrize("name", list(ws.CONTEXT))
def test_selection_from_page(w, tab, name):
    w.ribbon.setCurrentIndex(list(ws.PAGES).index(tab))
    obj = domain.layer(
        {"Equation": "Image", "Picture": "Image", "Shape": "Rectangle"}.get(name, name)
    )
    if name == "Equation":
        obj["formula"] = "E=hf"
    if name == "Slide":
        w.tracks.setCurrentRow(-1)
    else:
        w.layers.append(obj)
        w.sync(len(w.layers) - 1)
    assert w.ribbon.tabText(w.context_index) == name
    assert w.ribbon.tabText(w.ribbon.currentIndex()) == tab
    w.ribbon.setCurrentIndex(w.context_index)
    assert w.tools.currentWidget() is w.pages[name]
    assert {b.text() for b in w.tools.currentWidget().findChildren(Tool)} == {
        v for _, labels in ws.CONTEXT[name] for v in labels.split("|")
    }
    assert w.fields["gain"].isHidden() == (name not in ("Audio", "Video"))
    assert w.fields["size"].isHidden() == (name != "Text")
    w.tracks.setCurrentRow(-1)
    assert w.tools.currentWidget() is w.pages["Slide"]


@pytest.mark.parametrize("mode", list(ws.PRESETS))
@pytest.mark.parametrize("size", [(1366, 768), (1920, 1080), (3840, 2160)])
def test_presets(w, mode, size):
    w.resize(*size)
    w.commands[mode].trigger()
    QApplication.processEvents()
    tab, idx, visible = ws.PRESETS[mode]
    assert w.size() == QSize(*size)
    assert w.inspector.currentIndex() == idx
    assert w.ribbon.tabText(w.ribbon.currentIndex()) == tab
    assert w.timeline_dock.isVisible() == visible
    assert w.canvas.width() > 500 and w.canvas.height() >= 180
    assert not w.canvas.grab().isNull()


@pytest.mark.parametrize(
    "action,key,value",
    [
        ("Bold", "bold", False),
        ("Italic", "italic", True),
        ("Underline", "underline", True),
        ("Left", "align", "Left"),
        ("Right", "align", "Right"),
        ("Center", "align", "Center"),
        ("Bullets", "text", "• Your title"),
    ],
)
def test_format(w, action, key, value):
    before = w.snapshot()
    w.commands[action].trigger()
    assert w.obj[key] == value
    w.history(False)
    assert w.snapshot() == before


@pytest.mark.parametrize(
    "key,style", [(Qt.Key_B, "weight"), (Qt.Key_I, "italic"), (Qt.Key_U, "underline")]
)
def test_inline_runs(w, key, style, qtbot):
    box = InlineText(w, w.obj, w.canvas.rect())
    c = box.textCursor()
    c.setPosition(0)
    c.setPosition(4, c.MoveMode.KeepAnchor)
    box.setTextCursor(c)
    qtbot.keyClick(box, key, Qt.ControlModifier)
    box.finish()
    assert style in w.obj["runs"][0][2]
    assert w.obj["runs"][0][:2] == [0, 4]
    assert not w.canvas.grab().isNull()
    db.validate(w.data)


def test_documents(w, tmp_path):
    image = QImage(32, 24, QImage.Format_RGB32)
    image.fill(Qt.red)
    QApplication.clipboard().setImage(image)
    clipboard_ui.paste(w)
    clipboard_ui.copy(w, True)
    other = documents.new(w)
    other.confirm = lambda: True
    assert other.documents_bar.count() == 2 and not w.isVisible()
    clipboard_ui.paste(other)
    assert db.check_assets(other.root, other.data) == 1
    assert w.obj["asset"] != other.obj["asset"]
    other.history(False)
    assert len(other.slides) == 1 and len(w.layers) == 2
    documents.close(other, 1)
    assert w.isVisible() and w.documents_bar.count() == 1


def test_closing_background_tab_keeps_current_project(w, qtbot):
    background = documents.new(w)
    active = documents.new(background)
    qtbot.addWidget(active)
    assert active.isVisible()
    background.dirty = True
    background.confirm = lambda: False
    documents.close(active, 1)
    assert active.isVisible() and len(active.documents) == 3

    background.confirm = lambda: True
    documents.close(active, 1)
    assert active.isVisible() and not w.isVisible()
    assert active.documents == [w, active]
    assert active.documents_bar.currentIndex() == 1


def test_close_last_tab_returns_to_start(w, qtbot, monkeypatch, tmp_path):
    root = tmp_path / "Saved project"
    root.mkdir()
    assert w.save(destination=root)
    w.confirm = Studio.confirm.__get__(w)
    w.data["title"] = "Unsaved change"
    w.dirty = True
    buttons = w.documents_bar
    close_button = buttons.tabButton(0, QTabBar.RightSide) or buttons.tabButton(
        0, QTabBar.LeftSide
    )
    assert close_button is not None
    tab_visibility = [not widget.isHidden() for widget in (w.left, w.right, w.timeline_dock)]

    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Cancel)
    close_button.click()
    qtbot.waitUntil(lambda: not w.changing_tab)
    assert w.documents_bar.count() == 1 and w.dirty and w.root == root

    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Discard)
    close_button.click()
    qtbot.waitUntil(lambda: not w.changing_tab)
    assert w.empty_page is not None
    start = w.empty_page.widget()
    assert isinstance(start, Start) and start.isVisible()
    assert w.isVisible() and w.documents_bar.count() == 0
    assert not w.dirty and w.root != root
    assert not w.commands["Save"].isEnabled()
    assert not w.commands["Present from start"].isEnabled()
    options = {button.text().strip(): button for button in start.findChildren(QPushButton)}
    assert {"New lecture", "Open project", "Open PowerPoint or PDF"} <= options.keys()
    qtbot.keyClick(start, Qt.Key_Escape)
    assert start.isVisible()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: ("", ""))
    options["Open project"].click()
    assert start.isVisible() and w.documents_bar.count() == 0

    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", lambda *args: (str(root / "manifest.json"), "")
    )
    options["Open project"].click()
    assert w.empty_page is None and w.documents_bar.count() == 1
    assert w.root == root and w.data["title"] != "Unsaved change"
    assert w.commands["Save"].isEnabled() and w.commands["Present from start"].isEnabled()
    assert [not widget.isHidden() for widget in (w.left, w.right, w.timeline_dock)] == tab_visibility


def test_pinned(w):
    w.pin.setChecked(True)
    for i in range(w.ribbon.count()):
        w.ribbon.setCurrentIndex(i)
        assert w.inspector.currentIndex() == 0


def test_filter_reorder(w):
    w.s["title"] = "First"
    w.change("new")
    w.filter_slides.setText("first")
    assert not w.nav.item(0).isHidden() and w.nav.item(1).isHidden()
    w.filter_slides.clear()
    ws.reorder(w, 0)
    assert w.slides[1]["title"] == "First"
    w.history(False)
    assert w.slides[0]["title"] == "First"


def test_layers(w):
    w.commands["Layers"].trigger()
    assert w.layer_list.count() == 1
    ws.toggle(w, "locked")
    ws.toggle(w, "hidden")
    assert w.obj["locked"] and not w.obj["hidden"]
    ws.toggle(w, "locked")
    ws.toggle(w, "hidden")
    assert w.obj["hidden"]


def test_zoom(w):
    w.canvas.zoom_to(190)
    assert w.canvas.zoom == 190
    w.commands["Fit"].trigger()
    assert w.canvas.zoom == 100


def test_batch(w):
    w.change("copy")
    w.change("copy")
    w.nav.clearSelection()
    for row in (0, 1):
        w.nav.item(row).setSelected(True)
    clipboard_ui.copy(w, True)
    clipboard_ui.paste(w)
    assert len(w.slides) == 5
    db.validate(w.data)
    w.history(False)
    assert len(w.slides) == 3


@pytest.mark.parametrize("layout", [0, 1, 2])
def test_noncontiguous_reorder(w, layout, qtbot):
    from PySide6.QtCore import QPointF

    for _ in range(3):
        w.change("copy")
    for i, slide in enumerate(w.slides):
        slide["title"] = str(i)
    w.refresh()
    nav = w.nav
    w.views.setCurrentIndex(layout)
    QApplication.processEvents()
    assert not nav.iconSize().isEmpty()
    for row, mod in [(0, Qt.NoModifier), (2, Qt.ControlModifier)]:
        qtbot.mouseClick(
            nav.viewport(), Qt.LeftButton, mod, nav.visualItemRect(nav.item(row)).center()
        )
    assert clipboard_ui.page_rows(w) == [0, 2]

    class Drop:
        accepted = False

        def source(self):
            return nav

        def position(self):
            return QPointF(nav.visualItemRect(nav.item(3)).bottomRight())

        def acceptProposedAction(self):
            self.accepted = True

    event = Drop()
    nav.dropEvent(event)
    assert event.accepted
    assert [s["title"] for s in w.slides] == ["1", "3", "0", "2"]
    w.history(False)
    assert [s["title"] for s in w.slides] == ["0", "1", "2", "3"]
