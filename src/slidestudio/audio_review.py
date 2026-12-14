"""Suggestions only. Review times refer to the selected clip, in frames."""

import re
from copy import deepcopy

from . import finishing


def speech_suggestions(words):
    tokens = [re.sub(r"[^\w']", "", word.casefold()) for _, _, word in words]
    findings = []
    i = 0
    while i < len(tokens):
        a, b, text = words[i]
        if re.fullmatch(r"u+h+|u+m+|h+m+|e+r+m+|e+r+|a+h+", tokens[i]):
            findings.append([a, b, "Filler • " + text])
            i += 1
            continue
        for n in range(min(8, i, len(tokens) - i), 0, -1):
            if (
                tokens[i : i + n] == tokens[i - n : i]
                and all(tokens[i : i + n])
                and a - words[i - 1][1] <= 45
                and all(
                    words[j][0] - words[j - 1][1] <= 45 for j in range(i - n + 1, i + n)
                )
            ):
                findings.append(
                    [
                        a,
                        words[i + n - 1][1],
                        "Repeated • " + " ".join(tokens[i : i + n]),
                    ]
                )
                i += n
                break
        else:
            i += 1
    return findings


def analyze(path, offset, frames, speech=True):
    found = finishing.pauses(path, offset, frames)
    if speech:
        from . import ai

        model = ai.whisper_engine("whisper")
        words = []
        for base in range(0, frames, 1800):
            length = min(1800, frames - base)
            args = (path, offset + base, length, "Um, uh, hmm.")
            try:
                part = ai.window(model, *args, individual=True)
            except RuntimeError:
                if getattr(getattr(model, "model", None), "device", None) != "cuda":
                    raise
                model = ai.cpu_whisper("whisper")
                part = ai.window(model, *args, individual=True)
            words.extend((a + base, b + base, text) for a, b, text in part)
        found.extend(speech_suggestions(words))
    return sorted(found)


def edited(slide, index, intervals, whole=False):
    from .voice_track import splice

    obj = slide["layers"][index]
    if obj["kind"] not in ("Audio", "Video") or obj["locked"]:
        raise ValueError("Select an unlocked audio or video clip.")
    spans = []
    for a, b in sorted(intervals):
        if not 0 <= a < b <= obj["length"]:
            raise ValueError("Suggestion lies outside this clip.")
        if spans and a <= spans[-1][1]:
            spans[-1][1] = max(b, spans[-1][1])
        else:
            spans.append([a, b])
    if not spans or sum(b - a for a, b in spans) >= obj["length"]:
        raise ValueError("Choose cuts that leave some audio.")
    start = obj["start"]
    if whole:
        return finishing.cut(slide, [(start + a, start + b) for a, b in spans])
    if obj["kind"] != "Audio" or obj.get("group"):
        raise ValueError(
            "For a video or linked clip, select the whole-slide option to keep tracks synchronized."
        )
    trial = deepcopy(slide)
    parts = [trial["layers"][index]]
    for a, b in reversed(spans):
        parts, _ = splice(parts, {o["id"] for o in parts}, start + a, start + b)
    for o in parts:
        if o.get("narration"):
            o.update(produced=False, script="")
            o.pop("times", None)
    trial["layers"][index : index + 1] = parts
    return trial


def review(w):
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import (
        QCheckBox,
        QDialog,
        QHBoxLayout,
        QLabel,
        QListWidget,
        QListWidgetItem,
        QPushButton,
        QVBoxLayout,
    )

    from .assistant_ui import run

    w.stop()
    obj = w.obj
    if (
        not obj
        or obj["kind"] not in ("Audio", "Video")
        or obj["locked"]
        or not w.data["assets"].get(obj["asset"], {}).get("audio")
    ):
        return w.statusBar().showMessage(
            "Select an unlocked audio or video clip with sound first.", 6000
        )
    idx = w.index
    d = QDialog(w)
    d.setWindowTitle("Smart Audio")
    d.resize(710, 500)
    layout = QVBoxLayout(d)
    speech = QCheckBox(
        "Check English fillers and repeated phrases with local Whisper Tiny"
    )
    speech.setChecked(True)
    layout.addWidget(speech)
    scan = QPushButton("Scan selected clip")
    layout.addWidget(scan)
    rows = QListWidget()
    layout.addWidget(rows)
    whole = QCheckBox("Remove these times from every track and shorten the slide")
    if obj["kind"] == "Video" or obj.get("group"):
        whole.setChecked(True)
        whole.setEnabled(False)
    layout.addWidget(whole)
    status = QLabel(
        "Silence detection keeps a short pause. Uncheck speech analysis to scan without Whisper."
    )
    status.setWordWrap(True)
    layout.addWidget(status)
    controls = QHBoxLayout()
    layout.addLayout(controls)
    play = QPushButton("Listen around selection")
    cancel = QPushButton("Cancel")
    apply = QPushButton("Remove checked ranges")
    for btn in (play, cancel, apply):
        controls.addWidget(btn)
    apply.setEnabled(False)
    timer = QTimer(d)
    timer.setSingleShot(True)
    timer.timeout.connect(w.stop)

    def stop():
        timer.stop()
        w.stop()

    def listen():
        stop()
        if rows.currentItem():
            a, b = rows.currentItem().data(Qt.UserRole)
            w.seek(max(0, obj["start"] + a - 12))
            timer.start(round(1000 * (obj["start"] + b + 12 - w.t) / 30))
            w.toggle()

    def done(result, folder):
        for a, b, label in result:
            row = QListWidgetItem(
                f"{(obj['start'] + a) / 30:.2f} – {(obj['start'] + b) / 30:.2f} s    {label}"
            )
            row.setData(Qt.UserRole, [a, b])
            row.setCheckState(Qt.Unchecked)
            rows.addItem(row)
        rows.setCurrentRow(0)
        status.setText(
            f"{len(result)} suggestions. Check only the ranges you want to remove. Speech recognition can miss fillers."
        )

    def start():
        stop()
        rows.clear()
        apply.setEnabled(False)
        run(
            w,
            {
                "mode": "audio_review",
                "path": str(w.root / w.data["assets"][obj["asset"]]["path"]),
                "offset": obj["offset"],
                "frames": obj["length"],
                "speech": speech.isChecked(),
            },
            done,
        )

    def selected():
        return [
            rows.item(i).data(Qt.UserRole)
            for i in range(rows.count())
            if rows.item(i).checkState() == Qt.Checked
        ]

    def commit():
        stop()
        try:
            trial = edited(w.s, idx, selected(), whole.isChecked())
        except ValueError as exc:
            status.setText(str(exc))
            return
        w.before()
        w.slides[w.i] = trial
        w.index = min(idx, len(w.layers) - 1)
        w.redraw()
        w.backup()
        d.accept()

    scan.clicked.connect(start)
    play.clicked.connect(listen)
    rows.itemChanged.connect(lambda: apply.setEnabled(bool(selected())))
    apply.clicked.connect(commit)
    cancel.clicked.connect(d.reject)
    d.finished.connect(stop)
    d.exec()
    d.deleteLater()
