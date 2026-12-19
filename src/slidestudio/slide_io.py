"""Insert selected deck pages and publish presentation snapshots."""

from pathlib import Path
from tempfile import TemporaryDirectory
import os
from . import persistence as db
from .assistant_ui import run
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox


def append_pages(w, folder, first, last):
    data = db.read(folder / "manifest.json")
    if not 1 <= first <= last <= len(data["slides"]):
        raise ValueError("Choose an inclusive slide range within the deck.")
    data["slides"] = data["slides"][first - 1 : last]
    db.check_assets(folder, data)
    staged = {"assets": {}}
    mapped = {}
    for s in data["slides"]:
        for o in s["layers"]:
            key = o["asset"]
            if not key:
                continue
            if key not in mapped:
                a = data["assets"][key]
                meta = {
                    k: v for k, v in a.items() if k not in ("name", "path", "sha256")
                }
                mapped[key] = db.ingest(w.root, folder / a["path"], staged, meta)
            o["asset"] = mapped[key]
    w.before()
    w.data["assets"].update(staged["assets"])
    w.i += 1
    w.slides[w.i : w.i] = data["slides"]
    w.refresh()


def import_slides(w):
    w.stop()
    name = QFileDialog.getOpenFileName(
        w,
        "Insert slides after the current slide",
        "",
        "Slide decks (*.pptx *.ppt *.pdf)",
    )[0]
    if not name:
        return
    editable = False
    if Path(name).suffix.lower() != ".pdf":
        mode, ok = QInputDialog.getItem(
            w,
            "PowerPoint",
            "Import style",
            [
                "Rendered pages • preserve appearance (LibreOffice)",
                "Editable objects • simplified",
            ],
            0,
            False,
        )
        if not ok:
            return
        editable = mode.startswith("Editable")

    def done(count, folder):
        value, ok = QInputDialog.getText(
            w, "Insert slides", f"Page or range from 1 to {count}", text=f"1-{count}"
        )
        if not ok:
            return
        parts = value.split("-", 1)
        append_pages(w, folder, int(parts[0]), int(parts[-1]))

    run(w, dict(mode="deck", path=name, editable=editable), done)


def snapshots(data, root, path, frame):
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QImage, QPainter, QPdfWriter, QPageSize, QPageLayout
    from PySide6.QtCore import QSizeF, QMarginsF
    from . import render, media

    app = QApplication.instance() or QApplication([])
    dest = Path(path)
    ext = dest.suffix.lower()
    if ext not in (".pdf", ".pptx", ".png"):
        raise ValueError("Choose PDF, PPTX or PNG.")
    db.check_assets(Path(root), data)
    decoder = media.Decoder()
    with TemporaryDirectory(dir=dest.parent) as tmp:
        out = Path(tmp) / dest.name
        if ext == ".pptx":
            from pptx import Presentation
            from pptx.util import Inches

            deck = Presentation()
            deck.slide_width, deck.slide_height = Inches(13 + 1 / 3), Inches(7.5)
        if ext == ".pdf":
            pdf = QPdfWriter(str(out))
            pdf.setResolution(144)
            pdf.setPageSize(QPageSize(QSizeF(960, 540), QPageSize.Point))
            pdf.setPageMargins(QMarginsF(), QPageLayout.Point)
            writer = QPainter(pdf)
            if not writer.isActive():
                raise OSError("Cannot write PDF")
        try:
            for i, s in enumerate(data["slides"]):
                image = QImage(1920, 1080, QImage.Format_RGB32)
                t = min(s["frames"] - 1, frame if frame >= 0 else s["frames"] // 2)
                with QPainter(image) as painter:
                    render.paint(painter, s, data, Path(root), t, -1, decoder)
                if ext == ".pdf":
                    if i and not pdf.newPage():
                        raise OSError("Cannot add PDF page")
                    writer.drawImage(0, 0, image)
                else:
                    png = out if ext == ".png" else Path(tmp) / "page.png"
                    if not image.save(str(png)):
                        raise OSError("Cannot save slide")
                    if ext == ".pptx":
                        page = deck.slides.add_slide(deck.slide_layouts[6])
                        page.shapes.add_picture(
                            str(png), 0, 0, deck.slide_width, deck.slide_height
                        )
                        page.notes_slide.notes_text_frame.text = s.get("notes", "")
        finally:
            decoder.clear()
            if ext == ".pdf":
                writer.end()
                del writer, pdf
        if ext == ".pptx":
            deck.save(out)
        if not out.stat().st_size:
            raise OSError("Empty output")
        os.replace(out, dest)
    return str(dest)


def save_as(w):
    dialog = QMessageBox(w)
    dialog.setWindowTitle("Save as")
    dialog.setText("Choose a format")
    dialog.setInformativeText(
        "A SlideStudio project keeps editing and recordings. PowerPoint and PDF "
        "save a still image of each slide. PowerPoint also includes speaker notes."
    )
    project = dialog.addButton("SlideStudio project", QMessageBox.ActionRole)
    formats = {
        dialog.addButton("PowerPoint snapshots (.pptx)", QMessageBox.ActionRole): ".pptx",
        dialog.addButton("PDF (.pdf)", QMessageBox.ActionRole): ".pdf",
    }
    dialog.addButton(QMessageBox.Cancel)
    dialog.setDefaultButton(project)
    dialog.exec()
    chosen = dialog.clickedButton()
    dialog.deleteLater()
    if chosen == project:
        return w.save(True)
    if chosen in formats:
        return export_slides(w, formats[chosen], current=False)


def export_slides(w, ext, current):
    w.stop()
    name = QFileDialog.getSaveFileName(
        w,
        "Export slide snapshots",
        "slide" + ext if current else "lecture" + ext,
        f"Slides (*{ext})",
    )[0]
    if not name:
        return
    path = Path(name)
    if path.suffix.lower() != ext:
        path = Path(name + ext)
        if path.exists():
            return w.error("Choose a new filename.")
    data = dict(w.data, slides=[w.s] if current else w.slides)
    run(
        w,
        dict(
            mode="snapshots",
            data=data,
            root=str(w.root),
            path=str(path),
            frame=w.t if current else -1,
        ),
        lambda p, _: w.statusBar().showMessage("Saved " + p),
    )
