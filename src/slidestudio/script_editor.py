"""Reusable plain-text editor for notes and long narration prompts."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QTextOption
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
)


class ScriptBox(QPlainTextEdit):
    def keyPressEvent(self, event):
        # Accept the key in the focused editor even before the window manager
        # activates the dialog's shortcut context.
        if (
            event.key() in (Qt.Key_Return, Qt.Key_Enter)
            and (event.modifiers() & ~Qt.KeypadModifier) == Qt.ControlModifier
        ):
            event.accept()
            self.window().accept()
            return
        super().keyPressEvent(event)


def fit_dialog(dialog, desired, minimum=QSize(480, 300)):
    """Use logical screen pixels and leave room for window decorations."""
    area = dialog.parentWidget().screen().availableGeometry()
    limit = QSize(max(1, area.width() - 60), max(1, area.height() - 100))
    dialog.setMinimumSize(minimum.boundedTo(limit))
    dialog.resize(desired.expandedTo(minimum).boundedTo(limit))
    dialog.move(area.center() - dialog.rect().center())


def edit(w, title, prompt, initial):
    d = QDialog(w)
    d.setWindowTitle(title)
    d.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
    d.setSizeGripEnabled(True)
    key = "scriptEditorSize"
    fit_dialog(d, w.workspace.value(key, QSize(960, 660), type=QSize))
    layout = QVBoxLayout(d)
    layout.setContentsMargins(20, 16, 20, 16)
    layout.setSpacing(12)
    heading = QLabel()
    heading.setTextFormat(Qt.PlainText)
    heading.setWordWrap(True)
    heading.setStyleSheet("font-size:18px;font-weight:bold")
    heading.setText(f"Slide {w.i + 1} of {len(w.slides)}   ·   {prompt}")
    layout.addWidget(heading)
    box = ScriptBox()
    box.setAccessibleName(title)
    box.setLineWrapMode(QPlainTextEdit.WidgetWidth)
    box.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
    box.setTabChangesFocus(True)
    box.setStyleSheet("QPlainTextEdit {font-size:17px;padding:12px;}")
    box.setPlainText(initial)
    layout.addWidget(box, 1)
    stats = QLabel()
    stats.setWordWrap(True)
    layout.addWidget(stats)

    def refresh():
        text = box.toPlainText()
        count = len(text.split())
        stats.setText(
            f"{count:,} words   ·   {len(text):,} characters    |    Ctrl+Enter to apply    ·    Esc to cancel"
        )

    refresh()
    box.textChanged.connect(refresh)
    if title == "Speaker notes" or title.startswith("Narration •"):
        tip = QLabel(
            "Start each point on a new line. Type [pause 1.2] for a 1.2 second pause. Regenerate narration after editing."
        )
        tip.setWordWrap(True)
        layout.addWidget(tip)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    apply = buttons.button(QDialogButtonBox.Ok)
    apply.setText(
        {
            "Speaker notes": "Apply script",
            "Preview voice": "Preview",
            "Review spoken equation": "Append to script",
            "Instructor draft": "Apply draft",
        }.get(title, "Continue")
    )
    apply.setObjectName("primary")
    apply.setToolTip("Use this text and close the editor (Ctrl+Enter)")
    buttons.accepted.connect(d.accept)
    buttons.rejected.connect(d.reject)
    layout.addWidget(buttons)
    box.setFocus()
    accepted = bool(d.exec())
    if not d.isMaximized():
        w.workspace.setValue(key, d.size())
    result = box.toPlainText() if accepted else initial
    d.deleteLater()
    return result, accepted
