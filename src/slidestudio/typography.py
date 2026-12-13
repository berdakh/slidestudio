"""Per-range emphasis stored as plain text plus UTF-16 offsets, never embedded HTML."""

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextFormat,
    QTextOption,
)


def apply(doc, o):
    cursor = QTextCursor(doc)
    for first, last, fmt in o.get("runs", []):
        if not 0 <= first < last < doc.characterCount():
            continue
        cursor.setPosition(first)
        cursor.setPosition(last, QTextCursor.KeepAnchor)
        f = QTextCharFormat()
        if "color" in fmt:
            f.setForeground(QColor(fmt["color"]))
        if "weight" in fmt:
            f.setFontWeight(fmt["weight"])
        if "italic" in fmt:
            f.setFontItalic(fmt["italic"])
        if "underline" in fmt:
            f.setFontUnderline(fmt["underline"])
        cursor.mergeCharFormat(f)


def capture(doc):
    runs = []
    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            part = it.fragment()
            if part.isValid():
                f = part.charFormat()
                style = {}
                if f.hasProperty(QTextFormat.ForegroundBrush):
                    style["color"] = f.foreground().color().name().upper()
                if f.hasProperty(QTextFormat.FontWeight):
                    style["weight"] = int(f.fontWeight())
                if f.hasProperty(QTextFormat.FontItalic):
                    style["italic"] = f.fontItalic()
                if f.hasProperty(QTextFormat.TextUnderlineStyle):
                    style["underline"] = f.fontUnderline()
                if style:
                    runs.append(
                        [part.position(), part.position() + part.length(), style]
                    )
            it += 1
        block = block.next()
    return runs


def decorate(editor, key):
    c = editor.textCursor()
    old = c.charFormat()
    fmt = QTextCharFormat()
    if key == Qt.Key_B:
        bold = (
            old.fontWeight() >= QFont.Bold
            if old.hasProperty(QTextFormat.FontWeight)
            else editor.obj.get("bold", True)
        )
        fmt.setFontWeight(QFont.Normal if bold else QFont.Bold)
    elif key == Qt.Key_I:
        fmt.setFontItalic(
            not (
                old.fontItalic()
                if old.hasProperty(QTextFormat.FontItalic)
                else editor.obj.get("italic", False)
            )
        )
    else:
        fmt.setFontUnderline(
            not (
                old.fontUnderline()
                if old.hasProperty(QTextFormat.TextUnderlineStyle)
                else editor.obj.get("underline", False)
            )
        )
    editor.mergeCurrentCharFormat(fmt)


def draw(p, o, r, font, align):
    doc = QTextDocument()
    doc.setDocumentMargin(0)
    doc.setDefaultFont(font)
    doc.setDefaultTextOption(QTextOption(align))
    doc.setPlainText(o["text"])
    doc.setTextWidth(r.width())
    c = QTextCursor(doc)
    c.select(QTextCursor.Document)
    fmt = QTextCharFormat()
    fmt.setForeground(p.pen().color())
    c.mergeCharFormat(fmt)
    if o.get("spacing", 100) != 100:
        from PySide6.QtGui import QTextBlockFormat

        block = QTextBlockFormat()
        block.setLineHeight(o["spacing"], QTextBlockFormat.ProportionalHeight.value)
        c.mergeBlockFormat(block)
    apply(doc, o)
    p.save()
    p.setClipRect(r, Qt.IntersectClip)
    p.translate(r.x(), r.center().y() - doc.size().height() / 2)
    doc.drawContents(p)
    p.restore()


def clear(editor):
    editor.textCursor().setCharFormat(QTextCharFormat())
