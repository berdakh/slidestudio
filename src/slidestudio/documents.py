"""Independent document controllers with shared navigation, not a shared undo stack."""

from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QPushButton,
    QTabBar,
    QVBoxLayout,
    QWidget,
)


def install(w):
    w.documents = [w]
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
    tabs.setExpanding(False)
    tabs.setElideMode(Qt.ElideRight)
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
    w.setCentralWidget(center)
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
        with QSignalBlocker(bar):
            while bar.count() > len(w.documents):
                bar.removeTab(bar.count() - 1)
            for i, doc in enumerate(w.documents):
                label = (doc.root.name if doc.saved else doc.data["title"])[:32]
                if i == bar.count():
                    bar.addTab(label)
                bar.setTabText(i, label)
                bar.setTabToolTip(i, str(doc.root))
            bar.setCurrentIndex(w.documents.index(target))
            bar.setTabsClosable(len(w.documents) > 1)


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
    if i < 0 or i >= len(w.documents):
        return
    target = w.documents[i]
    if target is not w:
        switch(w, i)
    target.close()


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
