"""Live, manually advanced slide presentation with private speaker notes."""

from math import ceil, hypot

from PySide6.QtCore import QElapsedTimer, QEvent, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPointingDevice, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import media, x11
from .ink import annotation, hit
from .render import paint


POINTER_TOOLS = {
    Qt.Key_A: "Arrow",
    Qt.Key_P: "Pen",
    Qt.Key_H: "Highlighter",
    Qt.Key_R: "Eraser",
    Qt.Key_L: "Laser",
}
PEN_WIDTHS = {"Fine": 5, "Medium": 9, "Bold": 20}
PEN_COLORS = {
    "Red": "#e63b52",
    "Blue": "#2652d9",
    "Green": "#178144",
    "Black": "#171717",
    "White": "#ffffff",
}


class SlideSurface(QWidget):
    def __init__(self, session, name, *, interactive=False):
        super().__init__()
        self.session = session
        self.slide = None
        self.interactive = interactive
        self.stroke = None
        self.erase_from = None
        self.tools_button = None
        self.setMouseTracking(interactive)
        self.setAttribute(Qt.WA_TabletTracking, interactive)
        self.setAccessibleName(name)
        self.setMinimumSize(160, 90)

    def reset_gesture(self):
        self.stroke = None
        self.erase_from = None

    def show_slide(self, slide):
        self.reset_gesture()
        self.slide = slide
        self.update()

    def resizeEvent(self, event):
        if self.tools_button is not None:
            button = self.tools_button
            button.move(self.width() - button.width() - 12, 12)
        super().resizeEvent(event)

    def slide_rect(self):
        scale = min(self.width() / 1920, self.height() / 1080)
        width, height = 1920 * scale, 1080 * scale
        return QRectF(
            (self.width() - width) / 2, (self.height() - height) / 2, width, height
        )

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), Qt.black)
            if self.slide is None:
                return
            area = self.slide_rect()
            scale = area.width() / 1920
            painter.translate(area.topLeft())
            painter.scale(scale, scale)
            scene = dict(self.slide, dip=0)
            marks = self.session.marks.get(scene["id"])
            if marks:
                scene["layers"] = [*scene["layers"], *marks]
            paint(
                painter,
                scene,
                self.session.editor.data,
                self.session.editor.root,
                0,
                decoder=self.session.decoder,
            )

            if self.interactive and self.session.laser_point is not None:
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#fff4e8"))
                painter.drawEllipse(self.session.laser_point, 13, 13)
                painter.setBrush(QColor("#ed2339"))
                painter.drawEllipse(self.session.laser_point, 10, 10)

    def slide_point(self, position):
        area = self.slide_rect()
        position = position - area.topLeft()
        return [
            0,
            round(1920 * max(0, min(1, position.x() / area.width()))),
            round(1080 * max(0, min(1, position.y() / area.height()))),
        ]

    def begin_pointer(self, position, pressure=None, *, tablet_eraser=False):
        if (
            not self.interactive
            or self.slide is None
            or not self.slide_rect().contains(position)
        ):
            return False

        tool = "Eraser" if tablet_eraser else self.session.pointer_tool
        if tool == "Laser":
            return self.move_laser(position)
        _, x, y = self.slide_point(position)
        if tool == "Eraser":
            self.session.reset_laser()
            self.erase_from = (x, y)
            self.erase_to(position)
        elif tool in ("Pen", "Highlighter"):
            self.stroke = annotation(tool, 0, x, y)
            self.stroke["presenter"] = True
            if tool == "Pen":
                self.stroke["stroke"] = self.session.pen_width
                self.stroke["color"] = self.session.pen_color
                if pressure is not None:
                    self.stroke["pressure"] = [pressure]
            self.session.marks.setdefault(self.slide["id"], []).append(self.stroke)
            self.session.update_marks()
        else:
            return False
        return True

    def erase_to(self, position):
        _, x, y = self.slide_point(position)
        start_x, start_y = self.erase_from
        self.erase_from = (x, y)
        slide_id = self.slide["id"]
        marks = self.session.marks.get(slide_id)
        if not marks:
            return

        # Hit-test along the drag so sparse input events still erase crossed ink.
        dx, dy = x - start_x, y - start_y
        steps = max(1, ceil(hypot(dx, dy) / 14))
        points = [
            (start_x + dx * i / steps, start_y + dy * i / steps)
            for i in range(steps + 1)
        ]
        remaining = [
            mark for mark in marks
            if not any(hit(mark, px, py, 0) for px, py in points)
        ]
        if len(remaining) != len(marks):
            if remaining:
                self.session.marks[slide_id] = remaining
            else:
                self.session.marks.pop(slide_id)
            self.session.update_marks()

    def extend_stroke(self, position, pressure=None):
        point = self.slide_point(position)
        if point != self.stroke["points"][-1]:
            self.stroke["points"].append(point)
            if "pressure" in self.stroke:
                pressures = self.stroke["pressure"]
                pressures.append(pressures[-1] if pressure is None else pressure)
            self.session.update_marks()

    def move_laser(self, position):
        if not self.interactive or self.session.pointer_tool != "Laser":
            return False
        point = None
        if self.slide is not None and self.slide_rect().contains(position):
            _, x, y = self.slide_point(position)
            point = QPointF(x, y)
        self.session.set_laser(self, point)
        return True

    def leaveEvent(self, event):
        self.session.set_laser(self, None)
        super().leaveEvent(event)

    def drag_pointer(self, position, pressure=None):
        if self.erase_from is not None:
            self.erase_to(position)
        elif self.stroke is not None:
            self.extend_stroke(position, pressure)
        else:
            return False
        return True

    def end_pointer(self, position):
        handled = self.drag_pointer(position)
        self.reset_gesture()
        return handled

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.begin_pointer(event.position()):
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            event.buttons() & Qt.LeftButton and self.drag_pointer(event.position())
        ) or self.move_laser(event.position()):
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.end_pointer(event.position()):
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def tabletEvent(self, event):
        # Accept handled events so Qt doesn't synthesize a second mouse stroke.
        kind = event.type()
        position = event.position()
        if kind == QEvent.TabletPress and event.button() == Qt.LeftButton:
            handled = self.begin_pointer(
                position, event.pressure(),
                tablet_eraser=event.pointerType() == QPointingDevice.PointerType.Eraser,
            )
        elif kind == QEvent.TabletMove:
            handled = self.drag_pointer(position, event.pressure()) or self.move_laser(position)
        elif kind == QEvent.TabletRelease and event.button() == Qt.LeftButton:
            handled = self.end_pointer(position) or self.move_laser(position)
        else:
            handled = False
        event.setAccepted(handled)

    def contextMenuEvent(self, event):
        if not self.interactive:
            return super().contextMenuEvent(event)
        menu = self.session.pointer_menu(self)
        menu.exec(event.globalPos())
        menu.deleteLater()
        event.accept()


class Presentation(QDialog):
    def __init__(self, editor, slides, start, screen):
        super().__init__(editor)
        self.editor = editor
        self.slides = slides
        self.index = start
        self.screen_target = screen
        self.decoder = media.Decoder()
        self.blanked = False
        self.stage = None
        self.pointer_tool = "Arrow"
        self.pen_width = PEN_WIDTHS["Medium"]
        self.pen_color = PEN_COLORS["Red"]
        self.laser_source = None
        self.laser_point = None
        self.marks = {}
        self.show_keys = {
            Qt.Key_Right: lambda: self.advance(1),
            Qt.Key_Down: lambda: self.advance(1),
            Qt.Key_PageDown: lambda: self.advance(1),
            Qt.Key_Space: lambda: self.advance(1),
            Qt.Key_Left: lambda: self.advance(-1),
            Qt.Key_Up: lambda: self.advance(-1),
            Qt.Key_PageUp: lambda: self.advance(-1),
            Qt.Key_Home: lambda: self.go_to(0),
            Qt.Key_End: lambda: self.go_to(len(self.slides) - 1),
            Qt.Key_B: self.toggle_black,
            Qt.Key_E: self.clear_marks,
        }
        self.show_keys.update(
            {key: lambda tool=tool: self.set_pointer_tool(tool)
             for key, tool in POINTER_TOOLS.items()}
        )
        self.setWindowTitle("SlideStudio • Present")
        self.audience = SlideSurface(self, "Audience slide", interactive=True)
        if screen != editor.screen():
            self.stage = QDialog(self, Qt.Window)
            self.stage.setWindowTitle("SlideStudio • Audience")
            stage_layout = QVBoxLayout(self.stage)
            stage_layout.setContentsMargins(0, 0, 0, 0)
            stage_layout.addWidget(self.audience)
            self.stage.finished.connect(self.reject)
            self.finished.connect(self.stage.hide)
            self.bind_keys(self.stage)
            self.build_controls()
            self.bind_keys(self)
        else:
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(self.audience)
            self.audience.tools_button = self.pointer_button(self.audience)
            self.audience.tools_button.adjustSize()
            self.setFocusPolicy(Qt.StrongFocus)
            self.setFocus()
        self.finished.connect(self.decoder.clear)
        self.update_pointer_cursors()
        self.refresh()

    def pointer_menu(self, parent):
        menu = QMenu(parent)
        for key, tool in POINTER_TOOLS.items():
            action = menu.addAction(f"{tool}\t{QKeySequence(key).toString()}")
            action.setCheckable(True)
            menu.aboutToShow.connect(
                lambda a=action, selected=tool: a.setChecked(self.pointer_tool == selected)
            )
            action.triggered.connect(
                lambda _, selected=tool: self.set_pointer_tool(selected)
            )
        menu.addSeparator()
        self.pen_options(menu, "Pen width", PEN_WIDTHS, "pen_width")
        self.pen_options(menu, "Pen color", PEN_COLORS, "pen_color")
        menu.addSeparator()
        menu.addAction("Clear slide ink\tE", self.clear_marks)
        menu.addAction("End show\tEsc", self.reject)
        return menu

    def pen_options(self, parent, title, choices, attribute):
        menu = parent.addMenu(title)
        for label, value in choices.items():
            action = menu.addAction(label)
            action.setCheckable(True)
            menu.aboutToShow.connect(
                lambda a=action, v=value: a.setChecked(getattr(self, attribute) == v)
            )
            action.triggered.connect(
                lambda _, v=value: self.set_pen_option(attribute, v)
            )

    def set_pen_option(self, attribute, value):
        setattr(self, attribute, value)
        self.set_pointer_tool("Pen")

    def pointer_button(self, parent):
        button = QToolButton(parent)
        button.setText("Pointer tools")
        button.setFocusPolicy(Qt.NoFocus)
        button.setPopupMode(QToolButton.InstantPopup)
        button.setMenu(self.pointer_menu(button))
        return button

    def build_controls(self):
        self.resize(940, 690)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        header = QHBoxLayout()
        self.position = QLabel()
        header.addWidget(self.position, 1)
        self.elapsed = QLabel("00:00")
        header.addWidget(self.elapsed)
        layout.addLayout(header)

        split = QSplitter(Qt.Horizontal)
        previews = QWidget()
        column = QVBoxLayout(previews)
        column.setContentsMargins(0, 0, 0, 0)
        self.current = SlideSurface(self, "Current slide preview", interactive=True)
        self.current.setToolTip("Right-click for pointer and ink tools")
        self.next_slide = SlideSurface(self, "Next slide preview")
        column.addWidget(QLabel("Current slide"))
        column.addWidget(self.current, 2)
        self.next_label = QLabel("Next slide")
        column.addWidget(self.next_label)
        column.addWidget(self.next_slide, 1)
        split.addWidget(previews)

        notes_panel = QWidget()
        notes_layout = QVBoxLayout(notes_panel)
        notes_layout.setContentsMargins(12, 0, 0, 0)
        notes_layout.addWidget(QLabel("Speaker notes"))
        self.notes = QPlainTextEdit()
        self.notes.setAccessibleName("Speaker notes")
        self.notes.setReadOnly(True)
        self.notes.setPlaceholderText("No speaker notes for this slide.")
        self.notes.setStyleSheet("font-size: 22px;")
        notes_layout.addWidget(self.notes)
        split.addWidget(notes_panel)
        split.setSizes([540, 360])
        layout.addWidget(split, 1)

        controls = QHBoxLayout()
        controls.addWidget(self.pointer_button(self))
        self.previous = QPushButton("Previous")
        self.following = QPushButton("Next")
        self.blank = QPushButton("Black screen")
        self.blank.setCheckable(True)
        stop = QPushButton("End show")
        self.previous.clicked.connect(lambda: self.advance(-1))
        self.following.clicked.connect(lambda: self.advance(1))
        self.blank.toggled.connect(self.set_blanked)
        stop.clicked.connect(self.reject)
        for button in (self.previous, self.following, self.blank, stop):
            button.setAutoDefault(False)
            controls.addWidget(button)
        layout.addLayout(controls)
        self.clock = QElapsedTimer()
        self.clock.start()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_elapsed)
        self.timer.start(1000)
        self.finished.connect(self.timer.stop)

    def update_elapsed(self):
        seconds = self.clock.elapsed() // 1000
        minutes, seconds = divmod(seconds, 60)
        self.elapsed.setText(f"{minutes:02d}:{seconds:02d}")

    def bind_keys(self, window):
        for key, callback in self.show_keys.items():
            shortcut = QShortcut(QKeySequence(key), window, activated=callback)
            shortcut.setAutoRepeat(False)

    def keyPressEvent(self, event):
        # Handle clicker keys directly in single-screen fullscreen mode.
        if self.stage is None and event.key() in self.show_keys:
            if not event.isAutoRepeat():
                self.show_keys[event.key()]()
            event.accept()
        else:
            super().keyPressEvent(event)

    def advance(self, offset):
        self.go_to(self.index + offset)

    def go_to(self, index):
        index = max(0, min(index, len(self.slides) - 1))
        if index != self.index:
            self.index = index
            self.refresh()

    def toggle_black(self):
        if self.stage:
            self.blank.toggle()
        else:
            self.set_blanked(not self.blanked)

    def set_blanked(self, blanked):
        self.blanked = blanked
        self.reset_laser()
        if self.audience.tools_button is not None:
            self.audience.tools_button.setVisible(not blanked)
        self.audience.show_slide(None if blanked else self.slides[self.index])
        self.update_pointer_cursors()

    def set_pointer_tool(self, tool):
        self.pointer_tool = tool
        self.audience.reset_gesture()
        if self.stage:
            self.current.reset_gesture()
        self.reset_laser()
        self.update_pointer_cursors()

    def set_laser(self, source, point):
        if point is None and self.laser_source is not source:
            return
        self.laser_source = source if point is not None else None
        self.laser_point = point
        self.update_marks()

    def reset_laser(self):
        if self.laser_source is not None:
            self.set_laser(self.laser_source, None)

    def update_pointer_cursors(self):
        cursor = Qt.ArrowCursor if self.pointer_tool == "Arrow" else Qt.CrossCursor
        self.audience.setCursor(Qt.BlankCursor if self.blanked else cursor)
        if self.stage:
            self.current.setCursor(cursor)

    def update_marks(self):
        self.audience.update()
        if self.stage:
            self.current.update()
            self.next_slide.update()

    def clear_marks(self):
        self.marks.pop(self.slides[self.index]["id"], None)
        self.audience.reset_gesture()
        if self.stage:
            self.current.reset_gesture()
        self.update_marks()

    def refresh(self):
        self.reset_laser()
        slide = self.slides[self.index]
        self.audience.show_slide(None if self.blanked else slide)
        if self.stage:
            next_index = self.index + 1
            has_next = next_index < len(self.slides)
            self.current.show_slide(slide)
            self.next_slide.show_slide(self.slides[next_index] if has_next else None)
            self.next_label.setText("Next slide" if has_next else "End of deck")
            self.notes.setPlainText(slide.get("notes", ""))
            self.position.setText(f"Slide {self.index + 1} of {len(self.slides)}")
            self.previous.setEnabled(self.index > 0)
            self.following.setEnabled(has_next)

    def prepare_audience(self):
        window = self.stage or self
        window.winId()
        window.windowHandle().setScreen(self.screen_target)
        window.setGeometry(self.screen_target.geometry())
        if self.stage:
            window.showFullScreen()
            self.raise_()
            self.activateWindow()
        else:
            window.setWindowState(window.windowState() | Qt.WindowFullScreen)

    def prepare_controls(self):
        screen = self.editor.screen()
        area = screen.availableGeometry()
        self.winId()
        self.windowHandle().setScreen(screen)
        self.resize(self.size().boundedTo(area.size()))
        self.move(area.center() - self.rect().center())


def present(editor, from_start=False):
    indices = [i for i, slide in enumerate(editor.slides) if not slide.get("omit")]
    if not indices:
        return editor.error("There are no visible slides to present.")
    editor.stop()
    screens = x11.ordered_screens(editor)
    screen = screens[0]
    if len(screens) > 1:
        labels = [
            f"{i}  {item.name()}  {item.size().width()} × {item.size().height()}"
            for i, item in enumerate(screens, 1)
        ]
        label, ok = QInputDialog.getItem(
            editor, "Present slides", "Audience display", labels, 1, False
        )
        if not ok:
            return
        screen = screens[labels.index(label)]
    start = 0
    if not from_start:
        start = next(
            (position for position, index in enumerate(indices) if index >= editor.i),
            len(indices) - 1,
        )
    session = Presentation(editor, [editor.slides[i] for i in indices], start, screen)
    if session.stage:
        session.prepare_controls()
        QTimer.singleShot(0, session, session.prepare_audience)
    else:
        session.prepare_audience()
    session.exec()
    session.deleteLater()
