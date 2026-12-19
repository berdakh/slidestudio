"""Add or update editable slide number text layers as one undoable change."""

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QSpinBox

from .domain import layer


def number_layers(slide):
    return [item for item in slide["layers"] if item.get("slide_number") is True]


def apply(w, first, last, start):
    replacements = []
    for number, slide in enumerate(w.slides[first - 1 : last], start):
        existing = number_layers(slide)
        if existing:
            item = dict(existing[0], text=str(number), start=0, length=slide["frames"])
        else:
            item = dict(
                layer(text=str(number)),
                slide_number=True,
                x=1610, y=988, w=235, h=54, size=34, align="Right",
                color="#ffffff" if QColor(slide["bg"]).lightness() < 128 else "#20304a",
                length=slide["frames"],
            )
        layers = [obj for obj in slide["layers"] if obj not in existing] + [item]
        if layers != slide["layers"]:
            replacements.append((slide, layers))
    commit(w, replacements)


def remove(w):
    commit(w, [
        (slide, [obj for obj in slide["layers"] if obj.get("slide_number") is not True])
        for slide in w.slides if number_layers(slide)
    ])


def commit(w, replacements):
    if not replacements:
        return
    w.before()
    for slide, layers in replacements:
        slide["layers"] = layers
    w.refresh()
    w.backup()


def show(w):
    w.stop()
    dialog = QDialog(w)
    dialog.setWindowTitle("Slide numbers")
    form = QFormLayout(dialog)
    count = len(w.slides)
    values = []
    for label, limit, initial in (
        ("First slide", count, 1),
        ("Last slide", count, count),
        ("Start numbering at", 999999, 1),
    ):
        spin = QSpinBox()
        spin.setRange(1, limit)
        spin.setValue(initial)
        form.addRow(label, spin)
        values.append(spin)
    first, last, start = values
    first.valueChanged.connect(last.setMinimum)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText("Apply numbers")
    clear = buttons.addButton("Remove all numbers", QDialogButtonBox.ActionRole)
    clear.setEnabled(any(number_layers(slide) for slide in w.slides))
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)

    def clear_numbers():
        remove(w)
        dialog.reject()

    clear.clicked.connect(clear_numbers)
    form.addRow(buttons)
    if dialog.exec():
        apply(w, first.value(), last.value(), start.value())
    dialog.deleteLater()
