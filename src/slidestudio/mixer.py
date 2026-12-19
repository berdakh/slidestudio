"""Render per-clip DSP to new assets so the preview and export read identical samples."""

import math, subprocess
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QDialog,
    QTableWidget,
    QSpinBox,
    QCheckBox,
    QProgressBar,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QTableWidgetItem,
    QHBoxLayout,
)
from .platform_support import media_tool
from . import persistence as db, media
from .assistant_ui import run


def observe(w, player, key):
    from PySide6.QtMultimedia import QAudioBufferOutput

    output = QAudioBufferOutput(player)

    def peak(buf):
        if buf.isValid():
            import numpy as np

            fmt = buf.format().sampleFormat().name
            if fmt not in ("Int16", "Float", "Int32"):
                return
            a = np.frombuffer(
                buf.constData(),
                dtype={"Int16": "int16", "Int32": "int32", "Float": "float32"}[fmt],
            )
            if a.size:
                w.meters[key] = (
                    float(np.max(np.abs(a.astype(float))))
                    / {"Int16": 32768, "Int32": 2147483648, "Float": 1}[fmt]
                )

    output.audioBufferReceived.connect(peak)
    player.setAudioBufferOutput(output)


def process(folder, channels):
    result = []
    for i, c in enumerate(channels):
        eq = c["eq"]
        if not any(eq) and not c["compress"] and not c["gate"]:
            continue
        effects = []
        if c["gate"]:
            effects.append("agate=threshold=0.015:ratio=3:attack=12:release=180")
        for hz, g in zip((120, 1200, 6500), eq, strict=True):
            if g:
                effects.append(f"equalizer=f={hz}:width_type=o:w=1:g={int(g)}")
        if c["compress"]:
            effects.append(
                "acompressor=threshold=0.125:ratio=3:attack=10:release=150:makeup=1.4"
            )
        dest = folder / f"track-{i}.wav"
        subprocess.run(
            [
                media_tool("ffmpeg"),
                "-nostdin",
                "-v",
                "error",
                "-i",
                c["path"],
                "-map",
                "0:a:0",
                "-af",
                ",".join(effects),
                "-ar",
                "48000",
                str(dest),
            ],
            check=True,
        )
        result.append([i, dest.name, media.probe(dest)])
    return result


def show(w):
    w.stop()
    clips = [
        o
        for o in w.layers
        if not o.get("detached") and w.data["assets"].get(o["asset"], {}).get("audio")
    ]
    if not clips:
        return w.error("Add audio or video to this slide first.")
    d = w.mixer = QDialog(w)
    d.resize(1000, 360)
    d.setWindowTitle("Audio mixer")
    layout = QVBoxLayout(d)
    layout.addWidget(
        QLabel(
            "Input peaks during playback   •   EQ in dB   •   Apply creates new audio copies. Detach video audio for EQ."
        )
    )
    table = QTableWidget(len(clips), 10)
    layout.addWidget(table)
    table.setHorizontalHeaderLabels(
        [
            "Track",
            "Peak",
            "Gain %",
            "Mute",
            "Solo",
            "Low",
            "Mid",
            "High",
            "Gate",
            "Compress",
        ]
    )
    table.setColumnWidth(0, 195)
    for i, o in enumerate(clips):
        table.setItem(i, 0, QTableWidgetItem(o["text"][:28]))
        for j in range(1, 10):
            if j == 1:
                item = QProgressBar()
                item.setRange(0, 60)
            elif j in (3, 4, 8, 9):
                item = QCheckBox()
                item.setChecked(bool(o.get({3: "mute", 4: "solo"}.get(j, ""))))
            else:
                item = QSpinBox()
                item.setRange(0, 200) if j == 2 else item.setRange(-12, 12)
                if j == 2:
                    item.setValue(o["gain"])
            item.setEnabled(not o["locked"] and (j < 5 or o["kind"] == "Audio"))
            table.setCellWidget(i, j, item)
    table.resizeColumnsToContents()
    table.horizontalHeader().setMinimumSectionSize(69)
    table.setColumnWidth(0, 195)
    table.setColumnWidth(1, 120)
    table.horizontalHeader().setStretchLastSection(True)
    timer = QTimer(d)

    def update():
        for i, o in enumerate(clips):
            peak = (
                w.meters.get(o["id"], 0)
                if o["start"] <= w.t < o["start"] + o["length"]
                else 0
            )
            level = max(-60, round(20 * math.log10(max(0.001, peak))))
            meter = table.cellWidget(i, 1)
            meter.setValue(60 + level)
            meter.setFormat(str(level) + " dB")

    timer.timeout.connect(update)
    timer.start(90)
    bar = QHBoxLayout()
    layout.addLayout(bar)

    def apply():
        w.stop()
        channels = []
        for i, o in enumerate(clips):
            b = [table.cellWidget(i, j) for j in range(10)]
            channels.append(
                dict(
                    path=str(w.root / w.data["assets"][o["asset"]]["path"]),
                    gain=b[2].value(),
                    mute=b[3].isChecked(),
                    solo=b[4].isChecked(),
                    eq=[v.value() for v in b[5:8]],
                    gate=b[8].isChecked(),
                    compress=b[9].isChecked(),
                )
            )

        def done(results, folder):
            staged = {"assets": {}}
            keys = {
                i: db.ingest(w.root, folder / name, staged, meta)
                for i, name, meta in results
            }
            w.before()
            w.data["assets"].update(staged["assets"])
            for i, o in enumerate(clips):
                if o["locked"]:
                    continue
                o.update({k: channels[i][k] for k in ("gain", "mute", "solo")})
                if i in keys:
                    o.update(asset=keys[i], produced=False)
            w.redraw()
            d.accept()

        run(w, dict(mode="mixdown", channels=channels), done)

    for name, fn in [
        ("Play original / pause", w.toggle),
        ("Apply mix", apply),
        ("Cancel", d.reject),
    ]:
        button = QPushButton(name)
        button.clicked.connect(fn)
        bar.addWidget(button)
    d.exec()
    w.stop()
    timer.stop()
    del w.mixer
    d.deleteLater()
