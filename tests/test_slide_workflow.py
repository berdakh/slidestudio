import pytest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPlainTextEdit
from PySide6.QtCore import QTimer, Qt, QPoint
from PySide6.QtGui import QImage
from slidestudio import (
    starter,
    slide_io,
    clipboard_ui as actions,
    persistence as db,
    tools,
)
from slidestudio.studio import Studio
from slidestudio.slide_controls import equation_editor


@pytest.fixture
def editor(tmp_path, qtbot, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    w = Studio()
    w.confirm = lambda: True
    w.error = lambda x: pytest.fail(str(x))
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    yield w
    QApplication.clipboard().clear()


def test_clipboard(editor, qtbot):
    w = editor
    w.canvas.setFocus()

    def key(k):
        qtbot.keyClick(w.canvas, k, Qt.ControlModifier)

    QApplication.clipboard().setText("Alpha\nBeta")
    key(Qt.Key_V)
    assert w.obj["text"] == "Alpha\nBeta"
    orig = w.obj["id"]
    key(Qt.Key_C)
    w.change("new")
    w.canvas.setFocus()
    key(Qt.Key_V)
    assert len(w.layers) == 1 and w.obj["id"] != orig
    key(Qt.Key_X)
    assert not w.layers
    key(Qt.Key_V)
    image = QImage(128, 90, QImage.Format_RGB32)
    image.fill(Qt.red)
    QApplication.clipboard().setImage(image)
    key(Qt.Key_V)
    assert w.obj["kind"] == "Image"
    assert db.check_assets(w.root, w.data) == 1
    w.nav.setFocus()
    for k in (Qt.Key_C, Qt.Key_V):
        qtbot.keyClick(w.nav, k, Qt.ControlModifier)
    assert len(w.slides) == 3 and len(w.layers) == 2
    db.validate(w.data)


def test_dialog(editor):
    def fill():
        d = QApplication.activeModalWidget()
        box = d.findChild(QPlainTextEdit)
        assert d.width() >= 700 and d.height() >= 350
        QApplication.clipboard().setText("\\[x +\ny\\]")
        box.paste()
        d.accept()

    QTimer.singleShot(50, fill)
    assert equation_editor(editor, True, "test")[0] == "x + y"


def test_sample_export_import(editor, tmp_path):
    import pypdfium2
    from pptx import Presentation

    w = editor
    starter.open_sample(w)
    assert db.check_assets(w.root, w.data) == 2
    assert w.layers[-1]["kind"] == "Audio"
    assert len(w.slides) == 3
    video = w.slides[1]["layers"][-1]
    assert video["kind"] == "Video" and w.data["assets"][video["asset"]]["audio"]
    for ext in (".pptx", ".pdf", ".png"):
        slide_io.snapshots(w.data, w.root, tmp_path / ("pages" + ext), -1)
    deck = Presentation(tmp_path / "pages.pptx")
    assert (
        len(deck.slides) == 3
        and deck.slides[1].notes_slide.notes_text_frame.text == w.slides[1]["notes"]
    )
    assert len(pypdfium2.PdfDocument(tmp_path / "pages.pdf")) == 3
    assert QImage(str(tmp_path / "pages.png")).width() == 1920
    folder = tmp_path / "pages"
    folder.mkdir()
    assert tools.deck(folder, tmp_path / "pages.pdf") == 3
    slide_io.append_pages(w, folder, 2, 2)
    assert len(w.slides) == 4 and w.i == 1
    assert db.check_assets(w.root, w.data) == 3
    w.import_paths([w.root / w.data["assets"][video["asset"]]["path"]], True)
    assert w.i == 2 and len(w.slides) == 5 and w.layers[0]["kind"] == "Video"


def test_menu(editor):
    w = editor
    seen = []
    w.compact_button.setChecked(False)

    def popup():
        menu = QApplication.activePopupWidget()
        seen.extend(a.text() for a in menu.actions())
        menu.close()

    QTimer.singleShot(80, popup)
    actions.context(w, False, w.canvas.rect().center())
    assert "Edit text" in seen and "Insert image…" in seen
    QTimer.singleShot(80, popup)
    actions.context(w, True, QPoint(10, 10))
    assert "Duplicate slide" in seen and "Import slides…" in seen
    w.compact_button.click()
    assert not w.tools.isVisible() and w.ribbon.isVisible()
    w.compact_button.click()
    assert w.tools.isVisible()


@pytest.mark.parametrize("label, ext", [("PowerPoint snapshots (.pptx)", ".pptx"), ("PDF (.pdf)", ".pdf")])
def test_save_as_exports_deck(editor, monkeypatch, tmp_path, label, ext):
    from pptx import Presentation
    from pypdfium2 import PdfDocument
    from slidestudio.domain import slide

    editor.slides.append(dict(slide(), notes="Opening question for the class"))
    editor.refresh()
    editor.dirty = True
    original_root = editor.root
    basename = tmp_path / "lecture"
    dialogs = []

    def save_filename(parent, title, default, filters):
        dialogs.append((parent, filters))
        return str(basename), filters

    monkeypatch.setattr(QFileDialog, "getSaveFileName", save_filename)

    def choose_format():
        picker = QApplication.activeModalWidget()
        if isinstance(picker, QMessageBox):
            for button in picker.buttons():
                if button.text() == label:
                    button.click()
                    return
        if picker:
            picker.reject()

    QTimer.singleShot(30, choose_format)
    editor.commands["Save as"].trigger()
    assert dialogs == [(editor, f"Slides (*{ext})")]
    path = basename.with_suffix(ext)
    if ext == ".pptx":
        deck = Presentation(path)
        assert len(deck.slides) == 2
        assert deck.slides[1].notes_slide.notes_text_frame.text == editor.slides[1]["notes"]
    else:
        pdf = PdfDocument(path)
        try:
            assert len(pdf) == 2
        finally:
            pdf.close()
    assert editor.root == original_root and editor.dirty


def test_batch_slide_numbers_update_and_remove(editor):
    from slidestudio import domain, slide_numbers

    editor.slides.extend([domain.slide(), domain.slide()])
    editor.slides[1]["bg"] = "#182332"
    editor.slides[2]["frames"] = 600
    original = editor.slides[0]["layers"][0]
    editor.refresh()

    slide_numbers.apply(editor, 2, 3, 7)
    assert editor.slides[0]["layers"] == [original]
    second, = slide_numbers.number_layers(editor.slides[1])
    third, = slide_numbers.number_layers(editor.slides[2])
    assert (second["text"], third["text"]) == ("7", "8")
    assert second["color"] == "#ffffff" and third["length"] == 600
    slide_numbers.apply(editor, 1, 3, 1)
    assert [
        [item["text"] for item in slide_numbers.number_layers(slide)]
        for slide in editor.slides
    ] == [["1"], ["2"], ["3"]]
    assert slide_numbers.number_layers(editor.slides[2])[0]["id"] == third["id"]
    count = len(editor.undo_stack)
    slide_numbers.apply(editor, 1, 3, 1)
    assert len(editor.undo_stack) == count
    slide_numbers.remove(editor)
    assert all(not slide_numbers.number_layers(slide) for slide in editor.slides)
    assert editor.slides[0]["layers"] == [original]
    editor.history(False)
    assert slide_numbers.number_layers(editor.slides[2])[0]["text"] == "3"
