"""Semester planner and instructor review."""

from pathlib import Path
import json, shutil, tempfile
from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QLabel,
    QFileDialog,
    QSpinBox,
    QLineEdit,
    QDateEdit,
    QTabWidget,
    QWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QHeaderView,
    QInputDialog,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QAbstractItemView,
)
from . import academic as ac, persistence as db, media
from .ai_studio import button, title, line
from .authoring import choice
from .welcome import prefs


class Manager(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.root = None
        self.data = ac.new()
        self.changed = False
        self.resize(1120, 700)
        self.setWindowTitle("Academic Course Manager • SlideStudio 2.1.0")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 18)
        outer.setSpacing(14)
        heading = QLabel("Academic courses")
        heading.setStyleSheet("font-size:25px;font-weight:bold")

        def action(label, fn, primary=False):
            return button(label, lambda: self.guard(fn), primary)

        line(
            outer,
            heading,
            None,
            action("New course", self.new),
            action("Open course", self.load),
            action("Save course", self.save, True),
            action("Close", self.reject),
        )
        self.name = QLineEdit()
        self.term = QLineEdit()
        self.term.setMaximumWidth(175)
        self.date = QDateEdit()
        self.date.setDisplayFormat("dd MMM yyyy")
        self.date.setCalendarPopup(True)
        self.weeks = QSpinBox()
        self.weeks.setRange(1, 52)
        self.weeks.setSuffix(" weeks")
        line(
            outer,
            title("COURSE"),
            self.name,
            title("TERM"),
            self.term,
            title("START"),
            self.date,
            self.weeks,
        )
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)

        def page(text):
            widget = QWidget()
            self.tabs.addTab(widget, text)
            col = QVBoxLayout(widget)
            col.setContentsMargins(12, 16, 12, 12)
            col.setSpacing(12)
            return col

        plan = page("Semester plan")
        review = page("Question bank")
        publish = page("Moodle export")
        self.theme = choice(list(ac.THEMES))
        self.layout_name = choice(list(ac.LAYOUTS))
        self.week = QSpinBox()
        self.week.setRange(1, 15)
        line(
            plan,
            title("NEW LESSON"),
            QLabel("Week"),
            self.week,
            self.theme,
            self.layout_name,
            action("Create from template", self.create),
            None,
            action("Import lecture…", self.add),
        )
        self.listing = QTreeWidget()
        self.listing.setRootIsDecorated(False)
        self.listing.setHeaderLabels(
            ["Week", "Starts", "Lecture", "Video", "Questions"]
        )
        self.listing.setColumnWidth(0, 72)
        self.listing.setColumnWidth(1, 134)
        self.listing.setColumnWidth(3, 136)
        self.listing.header().setSectionResizeMode(2, QHeaderView.Stretch)
        self.listing.itemDoubleClicked.connect(lambda *_: self.guard(self.edit))
        self.listing.setStyleSheet(
            "QTreeWidget::item {padding:10px} QHeaderView::section {padding:8px;background:#243858;color:white;border:0}"
        )
        plan.addWidget(self.listing, 1)
        line(
            plan,
            action("Edit slides", self.edit, True),
            action("Reschedule", self.schedule),
            action("Rename", self.rename),
            action("Attach MP4", self.attach),
            action("Remove", self.remove),
            None,
            action("Draft questions", self.draft),
        )
        plan.addWidget(
            QLabel(
                "Import an AI Studio manifest.json to copy slides, media and any adjacent lecture.mp4. Original files stay in place."
            )
        )
        line(
            review,
            title("SHORT ANSWER"),
            QLabel("Edit drafts, then check the questions to include in Moodle."),
            None,
            action("Delete selected", self.delete_question),
        )
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["Include", "Lesson / slide", "Prompt", "Answer"]
        )
        self.table.setColumnWidth(0, 78)
        self.table.setColumnWidth(1, 195)
        self.table.setColumnWidth(3, 170)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setDefaultSectionSize(54)
        review.addWidget(self.table, 1)
        line(
            review,
            action("Draft for all lectures", lambda: self.draft(True)),
            None,
            action("Export approved XML", self.xml, True),
        )
        self.stats = QLabel()
        self.stats.setStyleSheet("font-size:18px;font-weight:bold")
        publish.addWidget(self.stats)
        publish.addWidget(title("01     STUDENT PACKAGE"))
        info = QLabel(
            "A SCORM 1.2 ZIP with a player for each lecture, optional captions and a Mark complete button. Upload the ZIP as a SCORM activity. Verify each attached video is current before publishing."
        )
        info.setWordWrap(True)
        publish.addWidget(info)
        line(publish, action("Build SCORM ZIP", self.export, True), None)
        publish.addWidget(title("02     INSTRUCTOR ONLY"))
        info = QLabel(
            "Import the Moodle XML file in the question bank, then add the questions to a quiz. This file contains answers. Keep it out of student resources."
        )
        info.setWordWrap(True)
        publish.addWidget(info)
        line(publish, action("Export question bank XML", self.xml), None)
        publish.addStretch()
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        self.weeks.valueChanged.connect(self.week.setMaximum)
        for signal in [
            self.name.textChanged,
            self.term.textChanged,
            self.date.dateChanged,
            self.weeks.valueChanged,
            self.theme.currentIndexChanged,
            self.layout_name.currentIndexChanged,
            self.table.itemChanged,
        ]:
            signal.connect(self.mark)
        self.date.dateChanged.connect(lambda *_: self.refresh())
        self.tabs.currentChanged.connect(lambda *_: self.refresh())
        last = prefs().value("academic", "")
        if last and (Path(last) / "course.json").is_file():
            try:
                self.open_root(Path(last))
                return
            except Exception as exc:
                self.status.setText(str(exc))
        self.populate()

    def guard(self, fn):
        try:
            return fn()
        except Exception as exc:
            QMessageBox.warning(self, "Academic courses", str(exc))

    def mark(self, *_):
        self.changed = True

    def populate(self):
        d = self.data
        self.name.setText(d["name"])
        self.term.setText(d["term"])
        self.weeks.setValue(d["weeks"])
        self.date.setDate(QDate.fromString(d["start"], Qt.ISODate))
        self.theme.setCurrentText(d["theme"])
        self.layout_name.setCurrentText(d["layout"])
        self.week.setValue(1)
        self.fill()
        self.refresh()
        self.changed = False

    def fill(self):
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        names = {v["id"]: v["title"] for v in self.data["items"]}
        for i, q in enumerate(self.data["questions"]):
            self.table.insertRow(i)
            for col, value in enumerate(
                [
                    "",
                    names[q["lesson"]] + " / " + str(q["slide"]),
                    q["prompt"],
                    q["answer"],
                ]
            ):
                cell = QTableWidgetItem(value)
                if col < 2:
                    cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
                if col == 0:
                    cell.setCheckState(Qt.Checked if q["approved"] else Qt.Unchecked)
                self.table.setItem(i, col, cell)
        self.table.blockSignals(False)

    def collect(self):
        self.data.update(
            name=self.name.text().strip(),
            term=self.term.text().strip(),
            start=self.date.date().toString(Qt.ISODate),
            weeks=self.weeks.value(),
            theme=self.theme.currentText(),
            layout=self.layout_name.currentText(),
        )
        for i, q in enumerate(self.data["questions"]):
            q.update(
                approved=self.table.item(i, 0).checkState() == Qt.Checked,
                prompt=self.table.item(i, 2).text(),
                answer=self.table.item(i, 3).text(),
            )

    def refresh(self):
        current = self.listing.currentItem()
        key = current.data(0, Qt.UserRole) if current else None
        self.listing.clear()
        count = 0
        for item in ac.ordered(self.data):
            path = ac.folder(self.root, item)
            video = path / "lecture.mp4"
            ready = video.is_file()
            count += int(ready)
            n = sum(q["lesson"] == item["id"] for q in self.data["questions"])
            row = QTreeWidgetItem(
                self.listing,
                [
                    str(item["week"]),
                    self.date.date()
                    .addDays(7 * (item["week"] - 1))
                    .toString("dd MMM yyyy"),
                    item["title"],
                    "Attached" if ready else "Needs MP4",
                    str(n),
                ],
            )
            row.setData(0, Qt.UserRole, item["id"])
            if item["id"] == key:
                self.listing.setCurrentItem(row)
        approved = sum(
            self.table.item(i, 0).checkState() == Qt.Checked
            for i in range(self.table.rowCount())
        )
        self.stats.setText(
            f"{count} / {len(self.data['items'])} videos attached     •     {approved} questions approved"
        )
        self.status.setText(
            str(self.root)
            if self.root
            else "Choose a name and save the course to a new or empty folder."
        )

    def open_root(self, root):
        data = ac.read(root)
        for item in data["items"]:
            ac.folder(root, item)
        self.root = root
        self.data = data
        self.populate()
        prefs().setValue("academic", str(root))

    def save(self):
        self.collect()
        ac.validate(self.data)
        if not self.root:
            name = QFileDialog.getExistingDirectory(
                self, "Choose an empty course folder"
            )
            if not name:
                return False
            root = Path(name)
            if any(root.iterdir()):
                raise ValueError("Choose an empty course folder.")
            self.root = root
        ac.save(self.root, self.data)
        prefs().setValue("academic", str(self.root))
        self.changed = False
        self.refresh()
        return True

    def leave(self):
        if not self.changed:
            return True
        a = QMessageBox.question(
            self,
            "Course edits",
            "Save changes to this course?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
        )
        return a == QMessageBox.Discard or (a == QMessageBox.Save and self.save())

    def reject(self):
        if self.guard(self.leave):
            super().reject()

    def new(self):
        if not self.leave():
            return
        self.data = ac.new()
        self.root = None
        self.populate()
        prefs().remove("academic")

    def load(self):
        if not self.leave():
            return
        path = QFileDialog.getOpenFileName(
            self, "Open semester", "", "Courses (course.json)"
        )[0]
        if path:
            self.open_root(Path(path).parent)

    def selected(self):
        row = self.listing.currentItem()
        if not row:
            raise ValueError("Select a lecture first.")
        return next(
            v for v in self.data["items"] if v["id"] == row.data(0, Qt.UserRole)
        )

    def insert(self, title, source=None):
        if not self.save():
            return
        item = ac.add(self.root, self.data, self.week.value(), title, source)
        self.save()
        self.listing.setCurrentItem(
            self.listing.topLevelItem(ac.ordered(self.data).index(item))
        )

    def create(self):
        name, ok = QInputDialog.getText(self, "Create lesson", "Title")
        if ok and name.strip():
            self.insert(name)

    def add(self):
        path = QFileDialog.getOpenFileName(
            self, "Import lecture", "", "Projects (manifest.json)"
        )[0]
        if path:
            self.insert(
                db.read(Path(path)).get("title") or Path(path).parent.name,
                Path(path).parent,
            )

    def edit(self):
        item = self.selected()
        if not self.save():
            return
        self.accept()
        self.w.open_path(ac.folder(self.root, item) / "manifest.json")

    def schedule(self):
        item = self.selected()
        week, ok = QInputDialog.getInt(
            self, "Reschedule", "Week", item["week"], 1, self.weeks.value()
        )
        if ok:
            item["week"] = week
            self.mark()
            self.save()

    def rename(self):
        item = self.selected()
        name, ok = QInputDialog.getText(
            self, "Rename lecture", "Title", text=item["title"]
        )
        if ok and name.strip():
            self.collect()
            item["title"] = name.strip()
            self.mark()
            self.fill()
            self.save()

    def attach(self):
        item = self.selected()
        path = QFileDialog.getOpenFileName(self, "Choose video", "", "MP4 (*.mp4)")[0]
        if not path:
            return
        dest = ac.folder(self.root, item) / "lecture.mp4"
        if (
            dest.exists()
            and QMessageBox.question(
                self, "Video", "Replace this lesson’s attached video?"
            )
            != QMessageBox.Yes
        ):
            return
        if not media.probe(Path(path))["width"]:
            raise ValueError("Choose a video file.")
        with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
            stage = Path(temp) / "lecture.mp4"
            shutil.copyfile(path, stage)
            stage.replace(dest)
        self.refresh()

    def remove(self):
        item = self.selected()
        if (
            QMessageBox.question(
                self,
                "Remove from plan",
                "Remove the lesson and questions from the plan? Its files stay on disk.",
            )
            != QMessageBox.Yes
        ):
            return
        self.collect()
        self.data["items"].remove(item)
        self.data["questions"] = [
            q for q in self.data["questions"] if q["lesson"] != item["id"]
        ]
        self.mark()
        self.fill()
        self.save()

    def draft(self, all_items=False):
        self.collect()
        targets = self.data["items"] if all_items else [self.selected()]
        seen = {(q["lesson"], q["slide"]) for q in self.data["questions"]}
        n = 0
        for item in targets:
            for q in ac.questions(self.root, item):
                if (item["id"], q["slide"]) not in seen:
                    self.data["questions"].append(q)
                    n += 1
        self.fill()
        self.tabs.setCurrentIndex(1)
        if n:
            self.mark()
        self.refresh()
        self.status.setText(
            f"{n} new drafts. Verify each answer, edit the prompt and check Include to approve."
            if n
            else "No additional drafts. Add explanatory notes to your slides first."
        )

    def delete_question(self):
        i = self.table.currentRow()
        if i >= 0:
            self.collect()
            self.data["questions"].pop(i)
            self.fill()
            self.mark()

    def xml(self):
        self.collect()
        payload = ac.quiz(self.data)
        path = QFileDialog.getSaveFileName(
            self, "Instructor question bank", "Questions.xml", "Moodle XML (*.xml)"
        )[0]
        if path:
            db.atomic_text(Path(path), payload.decode())
            self.status.setText("Question bank saved • " + path)

    def export(self):
        if not self.save():
            return
        path = QFileDialog.getSaveFileName(
            self, "Student package", "Lectures.zip", "SCORM (*.zip)"
        )[0]
        if path:
            ac.package(self.root, self.data, Path(path))
            self.status.setText("SCORM package saved • " + path)


def show(w):
    w.stop()
    d = Manager(w)
    d.exec()
    d.deleteLater()
