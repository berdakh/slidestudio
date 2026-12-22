"""Independent document controllers with shared navigation, not a shared undo stack."""

from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from shiboken6 import isValid
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QMenu,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTabBar,
    QVBoxLayout,
    QWidget,
)


def install(w):
    w.documents = [w]
    w.empty_page = None
    center = QWidget()
    stack = QVBoxLayout(center)
    stack.setContentsMargins(0, 0, 0, 0)
    stack.setSpacing(0)
    row = QHBoxLayout()
    row.setContentsMargins(6, 0, 6, 0)
    stack.addLayout(row)
    tabs = w.documents_bar = QTabBar()
    tabs.setObjectName("documents")
    tabs.setDrawBase(False)
    tabs.setTabsClosable(True)
    tabs.setExpanding(False)
    tabs.setElideMode(Qt.ElideMiddle)
    tabs.setMinimumWidth(80)
    row.addWidget(tabs, 1)
    fit = w.fit_slide = QPushButton("Fit slide")
    fit.setObjectName("documentButton")
    fit.setToolTip("Show the whole slide and center it (Ctrl+0)")
    fit.clicked.connect(w.commands["Fit"].trigger)
    row.addWidget(fit)
    w.tab_buttons = []
    for title, fn in [
        ("+ New tab", lambda: new(w)),
        ("Open tab…", lambda: open_tab(w)),
    ]:
        b = QPushButton(title)
        b.setObjectName("documentButton")
        w.tab_buttons.append(b)
        b.clicked.connect(lambda checked=False, action=fn: request(w, action))
        row.addWidget(b)
    stack.addWidget(w.takeCentralWidget(), 1)
    pages = w.document_pages = QStackedWidget()
    pages.addWidget(center)
    w.setCentralWidget(pages)
    close_tab = next(menu for menu in w.menus if menu.title() == "File").addAction(
        "Close tab"
    )
    close_tab.setShortcut("Ctrl+W")
    close_tab.setToolTip("Close this project and show Start when it is the last tab.")
    close_tab.triggered.connect(
        lambda: request(w, lambda: close(w, tabs.currentIndex()))
    )
    w.commands["Close tab"] = close_tab
    tabs.currentChanged.connect(lambda i: request(w, lambda: switch(w, i)))
    tabs.tabCloseRequested.connect(lambda i: request(w, lambda: close(w, i)))
    w.windowTitleChanged.connect(lambda *_: refresh(w))
    refresh(w)


def request(w, action):
    # Let the current mouse event finish and Qt dispose of stopped media
    # players before showing another window. Never spin a nested event loop.
    if getattr(w, "changing_tab", False):
        return
    w.changing_tab = True
    w.stop()
    editor = getattr(w.canvas, "editor", None)
    if editor is not None:
        editor.finish()
    if w.dirty:
        w.backup()
    for button in w.tab_buttons:
        button.setEnabled(False)

    def perform():
        try:
            if w.isVisible():
                action()
        finally:
            w.changing_tab = False
            for button in w.tab_buttons:
                button.setEnabled(True)

    QTimer.singleShot(0, w, perform)


def refresh(w):
    for target in w.documents:
        bar = target.documents_bar
        docs = [] if target.empty_page is not None else w.documents
        with QSignalBlocker(bar):
            while bar.count() > len(docs):
                bar.removeTab(bar.count() - 1)
            for i, doc in enumerate(docs):
                label = doc.root.name if doc.saved else doc.data["title"]
                if i == bar.count():
                    bar.addTab(label)
                bar.setTabText(i, label)
                bar.setTabToolTip(i, str(doc.root))
            if docs:
                bar.setCurrentIndex(docs.index(target))


def open_tab(w):
    from .recording_folders import parent_path

    name = QFileDialog.getOpenFileName(
        w, "Open in a new tab", str(parent_path(w.workspace)), "Project (manifest.json)"
    )[0]
    if name:
        new(w, Path(name))


def new(w, path=None):
    if path:
        for j, doc in enumerate(w.documents):
            if doc.root.resolve() == path.parent.resolve():
                switch(w, j)
                return doc
    from .studio import Studio

    w.stop()
    other = Studio()
    if path:
        other.open_path(str(path))
        if other.root.resolve() != path.parent.resolve():
            other.close()
            other.deleteLater()
            return
    other.documents = w.documents
    w.documents.append(other)
    switch(w, len(w.documents) - 1)
    return other


def switch(w, i):
    if i < 0 or i >= len(w.documents):
        return
    dest = w.documents[i]
    refresh(w)
    if dest is w:
        return
    w.stop()
    dest.restoreGeometry(w.saveGeometry())
    dest.show()
    dest.raise_()
    dest.activateWindow()
    w.hide()


def close(w, i):
    if 0 <= i < len(w.documents):
        close_project(w.documents[i])


def close_project(target):
    if not target.allow_close_export(lambda: close_project(target)):
        return
    if len(target.documents) == 1:
        if target.can_close_document() and target.confirm():
            show_empty_workspace(target)
        return
    target.close()


def show_empty_workspace(w):
    from .domain import project
    from .persistence import draft
    from .welcome import Start

    # Clear the project, undo history and media before showing the dashboard.
    w.reset(project(), draft(), False)
    page = w.empty_page = QScrollArea()
    page.setFrameShape(QFrame.NoFrame)
    page.setWidgetResizable(True)
    page.setWidget(Start(w, embedded=True))
    w.document_pages.addWidget(page)
    w.document_pages.setCurrentWidget(page)
    w.project_chrome = [
        widget for widget in (w.top, w.left, w.right, w.timeline_dock, w.statusBar())
        if not widget.isHidden()
    ]
    for widget in w.project_chrome:
        widget.hide()

    available = {"New", "Open", "Open deck", "Recover", "Tutorial and command guide"}
    actions = set(w.commands.values())
    for menu in w.menuBar().findChildren(QMenu):
        actions.update(menu.actions())
    w.project_actions = [
        action
        for action in actions
        if isValid(action)
        and action.isEnabled()
        and not action.menu()
        and action.text().replace("&", "") not in available
    ]
    for action in w.project_actions:
        action.setEnabled(False)
    w.setWindowTitle("SlideStudio Professional")
    refresh(w)


def show_document(w):
    page = w.empty_page
    if page is None:
        return
    w.empty_page = None
    for action in w.project_actions:
        if isValid(action):
            action.setEnabled(True)
    w.project_actions.clear()
    for widget in w.project_chrome:
        widget.show()
    w.project_chrome.clear()
    w.document_pages.removeWidget(page)
    page.deleteLater()
    refresh(w)


def closed(w):
    docs = w.documents
    if len(docs) < 2:
        return
    active = w.isVisible()
    i = docs.index(w)
    docs.remove(w)
    w.documents = [w]
    dest = docs[min(i, len(docs) - 1)]
    refresh(dest)
    if active:
        dest.restoreGeometry(w.saveGeometry())
        dest.show()
        dest.activateWindow()
    w.deleteLater()
