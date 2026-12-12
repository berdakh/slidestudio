"""Post-production actions for the selected slide and clip."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QVBoxLayout,
    QTreeWidget,
    QTreeWidgetItem,
    QDialogButtonBox,
    QInputDialog,
)
from . import finishing, persistence as db
from .assistant_ui import run


def choose(w, mode):
    w.stop()
    o = w.obj
    if not o or o["locked"] or not o["asset"]:
        return w.error("Select an unlocked media clip first.")
    meta = w.data["assets"][o["asset"]]
    if mode == "presenter" and o["kind"] != "Video":
        return w.error("Select a camera video first.")
    if mode == "enhance" and o["kind"] != "Audio":
        return w.error("Select an audio layer. Detach video audio first.")
    if mode != "presenter" and (not meta.get("audio") or o.get("detached")):
        return w.error("Select a clip with audio.")
    frames = min(o["length"], w.s["frames"] - o["start"])
    if frames <= 0:
        return w.error("Clip is outside the slide.")
    request = dict(
        mode=mode, path=str(w.root / meta["path"]), offset=o["offset"], frames=frames
    )
    if mode == "captions":
        request["size"] = "whisper"
    if mode == "presenter":
        style, ok = QInputDialog.getItem(
            w,
            "Presenter",
            "Layout",
            [
                "Remove background • automatic framing",
                "Circle • automatic framing",
                "Circle • original background",
            ],
            0,
            False,
        )
        if not ok:
            return
        if style.startswith("Circle • original"):
            w.before()
            o.update(presenter=True, circle=True, x=1460, y=80, w=390, h=390)
            w.redraw()
            return

    def done(result, folder):
        if mode in ("captions", "pauses"):
            return review(w, o, result)
        presenter = mode == "presenter"
        out = folder / ("presenter.mkv" if presenter else "studio.wav")
        staged = {"assets": {}}
        key = db.ingest(w.root, out, staged, result)
        w.before()
        w.data["assets"].update(staged["assets"])
        o.update(asset=key, offset=0, length=frames, produced=False)
        if presenter:
            o.update(
                presenter=True,
                circle=style.startswith("Circle"),
                x=1460,
                y=80,
                w=390,
                h=390,
                crop=0,
            )
        else:
            o.update(text="Enhanced • " + o["text"], gain=100)
        w.redraw()

    run(w, request, done)


def review(w, o, rows):
    if not rows:
        return w.statusBar().showMessage("No matching intervals found.")
    dialog = QDialog(w)
    dialog.setWindowTitle("Edit by transcript and pauses")
    dialog.resize(800, 490)
    layout = QVBoxLayout(dialog)
    layout.addWidget(
        QLabel(
            "Check passages to remove across all slide tracks. Double-click to seek. Undo restores the edit."
        )
    )
    tree = QTreeWidget()
    tree.setRootIsDecorated(False)
    tree.setHeaderLabels(["Remove", "Slide time", "Transcript or pause"])
    tree.setColumnWidth(1, 155)
    layout.addWidget(tree)
    for a, b, text in rows:
        a += o["start"]
        b += o["start"]
        row = QTreeWidgetItem(tree, ["", f"{a / 30:.2f} – {b / 30:.2f} s", text])
        row.setCheckState(0, Qt.Unchecked)
        row.setData(0, Qt.UserRole, (a, b))
    tree.itemDoubleClicked.connect(lambda r, _: w.seek(r.data(0, Qt.UserRole)[0]))
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText("Remove checked passages")
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    if dialog.exec():
        spans = [
            r.data(0, Qt.UserRole)
            for r in (tree.topLevelItem(i) for i in range(len(rows)))
            if r.checkState(0) == Qt.Checked
        ]
        if spans:
            s = finishing.cut(w.s, spans)
            w.before()
            w.slides[w.i] = s
            w.index = -1
            w.refresh()
            w.seek(min(a for a, b in spans))
    dialog.deleteLater()
