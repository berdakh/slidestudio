"""Original line artwork and keyboard-operable ribbon controls."""

from functools import lru_cache
from PySide6.QtWidgets import QPushButton
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QColor, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

paths = {
    "fill": "M4 12L13 3L21 11L12 20Z M7 3L14 10 M5 12H19 M7 14H17 M9 16H15",
    "empty": "M3 5H21V19H3Z M2 22L22 2",
    "noline": "M3 9V5H8 M16 5H21V9 M21 15V19H16 M8 19H3V15 M2 22L22 2",
    "weight": "M3 5H21 M3 11H21 M3 12H21 M3 17H21 M3 18H21 M3 19H21",
    "folder": "M2 19V5H9L12 8H22V19Z M2 11H22",
    "deck": "M3 3H21V16H3Z M12 16V22M7 22L12 17L17 22 M7 12L11 8L14 11L18 7",
    "save": "M3 3H17L21 7V21H3Z M7 3V10H16V3 M7 21V14H17V21",
    "add": "M2 5H22V19H2Z M12 8V16M8 12H16",
    "copy": "M8 8H21V21H8Z M4 16H3V3H16V4",
    "up": "M12 21V3M5 10L12 3L19 10",
    "down": "M12 3V21M5 14L12 21L19 14",
    "undo": "M8 4L2 10L8 16 M2 10H14Q21 10 21 20",
    "redo": "M16 4L22 10L16 16 M22 10H10Q3 10 3 20",
    "text": "M4 7V4H20V7M12 4V20M8 20H16",
    "box": "M3 5H21V19H3Z",
    "oval": "M2 12a10 8 0 1 0 20 0a10 8 0 1 0 -20 0",
    "photo": "M3 3H21V21H3Z M3 17L8 12L12 16L17 10L21 14M8 7h1",
    "video": "M2 5H16V19H2Z M16 10L22 6V18L16 14",
    "play": "M6 3L21 12L6 21Z",
    "check": "M3 5H21V19H3Z M7 12L10 15L17 8",
    "audio": "M2 10V14M6 6V18M10 2V22M14 7V17M18 5V19M22 10V14",
    "mic": "M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1 -6 0Z M5 11a7 7 0 0 0 14 0 M12 18V22M8 22H16",
    "sliders": "M3 6H21M3 12H21M3 18H21 M7 4V8M16 10V14M10 16V20",
    "list": "M4 6H5M4 12H5M4 18H5M9 6H21M9 12H21M9 18H21",
    "magic": "M10 4Q10 12 2 12Q10 12 10 21Q10 12 18 12Q10 12 10 4ZM19 2V8M16 5H22",
    "key": "M12 3L21 12L12 21L3 12Z M9 12H15M12 9V15",
    "split": "M4 4L21 20M4 20L21 4M4 4m-2 0a2 2 0 1 0 4 0a2 2 0 1 0 -4 0M2 20a2 2 0 1 0 4 0a2 2 0 1 0 -4 0",
    "trash": "M3 6H21M9 3H15M6 6L7 21H17L18 6M10 10V17M14 10V17",
    "mark": "M6 21V3H20L16 8L20 13H6",
    "export": "M12 16V2M6 8L12 2L18 8M3 14V21H21V14",
    "home": "M2 11L12 2L22 11 M5 10V21H10V14H14V21H19V10",
    "math": "M20 7V4H5L13 12L5 20H20V17",
    "link": "M9 15L15 9M6 12L4 14A4 4 0 0 0 10 20L13 17M11 7L14 4A4 4 0 0 1 20 10L18 12",
    "clock": "M2 12a10 10 0 1 0 20 0a10 10 0 1 0 -20 0M12 6V12L16 14",
}
groups = {
    "folder": "Project",
    "deck": "Open deck|Test Wayland",
    "save": "Save|Save as",
    "add": "New slide",
    "copy": "Duplicate",
    "up": "↑",
    "down": "↓",
    "undo": "Undo|Restore script",
    "redo": "Redo",
    "text": "Text|Script|Instructor drafts|Slide design",
    "box": "Rectangle",
    "oval": "Ellipse",
    "photo": "Image",
    "video": "Import|Produce lecture|● Record|Presenter",
    "play": "Play / pause|Play through|Preview voice|Present|Present from start",
    "check": "Pointer targets|Quality check|Diagnostics",
    "audio": "Show waveform|Detach audio|Reduce background noise|Audio mixer|Enhance voice|Trim silence",
    "mic": "Voice Studio|Narrate|Narrate all slides with scripts…|Retake sentence|Record from start of slide…",
    "sliders": "Properties|Voice settings|Clip settings|Performance",
    "magic": "Teaching assistant|Science lab|Lecture Director|AI Studio|Draft scripts|Suggest animation…|Models|Set or remove animation…|Slide fade",
    "key": "Set keyframe",
    "split": "Crossfade|Split|Transcript cuts",
    "trash": "Delete layer|Clear keys|Ripple delete",
    "mark": "Marker",
    "export": "Publishing center|Export MP4|Export SRT|Export queue",
    "math": "LaTeX|Insert or edit equation…|Read equation|Create Manim slide…",
    "link": "Link",
    "clock": "Project tools|Recover|Versions",
}
paths.update(
    {
        "layout": "M2 4H22V20H2Z M2 10H22M11 10V20",
        "layers": "M2 8L12 3L22 8L12 13Z M2 12L12 17L22 12M2 16L12 21L22 16",
        "paste": "M7 5H4V21H20V5H17M8 3H16V7H8Z M8 12H16M8 16H14",
        "align": "M3 3V21M7 5H21V10H7ZM7 14H16V19H7Z",
        "crop": "M6 2V18H22M2 6H18V22",
        "pause": "M6 4H9V20H6ZM15 4H18V20H15Z",
        "speed": "M3 17A10 10 0 1 1 21 17 M12 14L17 8M6 17H18",
        "wave": "M2 12H6L9 4L13 20L17 8L19 12H22",
        "bold": "M6 3H13A4 4 0 0 1 13 12H6ZM6 12H15A4 4 0 0 1 15 21H6Z",
        "italic": "M10 4H20M4 20H14M15 4L9 20",
        "underline": "M6 3V11A6 6 0 0 0 18 11V3M4 21H20",
        "color": "M5 16L12 3L19 16M8 11H16M3 21H21",
        "grid": "M3 3H21V21H3ZM3 12H21M12 3V21",
    }
)
groups.update(
    {
        "layout": "Layout",
        "layers": "Layers",
        "paste": "Paste",
        "align": "Align",
        "crop": "Crop|Reset crop",
        "pause": "Freeze",
        "speed": "Speed",
        "wave": "Transcript cuts",
        "bold": "Bold",
        "italic": "Italic",
        "underline": "Underline",
        "color": "Color|Background",
        "grid": "Grid",
    }
)
lookup = {k: g for g, items in groups.items() for k in items.split("|")}
lookup.update(
    {
        "Video slide": "video",
        "Copy": "copy",
        "Cut": "split",
        "Media": "photo",
        "Replace": "folder",
        "Mute": "audio",
        "Solo": "mic",
        "Import slides": "deck",
        "Slide PNG": "photo",
        "Font": "text",
        "Raise": "up",
        "Lower": "down",
        "Test X11": "deck",
    }
)
short = {
    "↑": "Up",
    "↓": "Down",
    "Produce lecture": "Produce",
    "Quality check": "Check",
    "New slide": "Blank",
    "Insert or edit equation…": "Equation",
    "Create Manim slide…": "Manim",
    "Preview voice": "Preview",
    "Retake sentence": "Retake",
    "Read equation": "Read math",
    "Draft scripts": "Draft",
    "Voice settings": "Voice",
    "Restore script": "Restore",
    "Narrate all slides with scripts…": "Narrate all",
    "Whisper captions for selected clip": "Captions",
    "● Record": "Record",
    "Record from start of slide…": "From start",
    "Reduce background noise": "Denoise",
    "Show waveform": "Waveform",
    "Set or remove animation…": "Animation",
    "Suggest animation…": "Suggest",
    "Play / pause": "Play",
    "Export MP4": "Video",
    "Export SRT": "Subtitles",
}


@lru_cache(192)
def icon(name, color="#315fdb"):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{paths[name]}" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="none"/></svg>'
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    QSvgRenderer(svg.encode()).render(p)
    p.end()
    return QIcon(pix)


class Tool(QPushButton):
    def __init__(self, label):
        super().__init__(label)
        self.caption = short.get(label, label)
        self.kind = lookup.get(label, "list")
        self.setFixedSize(
            max(58, self.fontMetrics().horizontalAdvance(self.caption) + 19), 62
        )
        self.setCursor(Qt.PointingHandCursor)
        self.recolor(False)

    def recolor(self, dark):
        self.dark = dark
        c = "#95c4fc" if dark else "#2855ce"
        if self.kind in ("photo", "video", "play", "export", "layers", "save", "wave"):
            c = "#90cfb0" if dark else "#008271"
        if self.kind in (
            "split",
            "paste",
            "folder",
            "clock",
            "key",
            "speed",
            "crop",
            "layout",
        ):
            c = "#fbb86c" if dark else "#af5c12"
        if self.kind in ("magic", "mic", "audio"):
            c = "#d58cff" if dark else "#7741c7"
        if self.kind == "trash" or self.text() == "● Record":
            c = "#ea9090" if dark else "#c4324e"
        if self.kind == "check":
            c = "#6acad8" if dark else "#008370"
        self.setIcon(icon(self.kind, c))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.underMouse() or self.hasFocus() or self.isDown():
            rect = self.rect().adjusted(2, 2, -2, -4)
            if self.isDown():
                p.translate(0, 1)
                fill = "#272727" if self.dark else "#dce6fc"
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 65 if self.dark else 24))
                p.drawRoundedRect(rect.translated(0, 2), 7, 7)
                fill = "#4a4a4a" if self.dark else "#edf3ff"
            edge = "#606060" if self.dark else "#c2d4f6"
            p.setPen(QColor("#6396ff" if self.hasFocus() else edge))
            p.setBrush(QColor(fill))
            p.drawRoundedRect(rect, 7, 7)
        self.icon().paint(p, (self.width() - 24) // 2, 7, 24, 24)
        f = p.font()
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QColor("#eeeeee" if self.dark else "#243650"))
        p.drawText(0, 30, self.width(), 22, Qt.AlignCenter, self.caption)
        p.end()
