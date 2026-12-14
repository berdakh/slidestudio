"""Local diagram proposals. Only plain labels are accepted from the model."""

import re
import subprocess

from .domain import layer


def labels(text):
    items = []
    for line in re.split(r"\n|→|->", text):
        line = re.sub(r"^(?:[-*•]|\d+[.)])\s*", "", line.strip()).strip()
        if line and not line.startswith(("```", "[end of text]")):
            items.append(line)
    if not 2 <= len(items) <= 6 or any(len(item) > 38 for item in items):
        raise ValueError(
            "Enter 2–6 steps, one per line, with up to 38 characters each."
        )
    return items


def generate(folder, prompt):
    from .writer import child_guard, prepare_vision

    exe, base = prepare_vision(folder)
    instruction = (
        "Describe a scientific process as a sequence of 3 to 5 short diagram labels. "
        "Return ONLY one stage per line, each at most 26 characters. No title, numbering, explanation or markdown. "
        "Keep the order and terminology in this request.\n" + prompt[:800]
    )
    result = subprocess.run(
        [
            str(exe.with_name("llama-completion")),
            "-m",
            str(base / "qwen.gguf"),
            "-ngl",
            "0",
            "-t",
            "4",
            "-c",
            "2048",
            "-n",
            "140",
            "--temp",
            "0",
            "--no-warmup",
            "--simple-io",
            "--no-display-prompt",
            "--conversation",
            "--single-turn",
            "-p",
            instruction,
        ],
        cwd=folder,
        check=False,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=300,
        preexec_fn=child_guard,
    )
    if result.returncode or not result.stdout.strip():
        raise RuntimeError("Diagram generation failed. " + result.stderr[-350:])
    raw = (
        re.sub(r"\x1b\[[0-9;]*m", "", result.stdout)
        .replace("[end of text]", "")
        .strip()
    )
    try:
        return "\n".join(labels(raw))
    except ValueError:
        return raw[:800]


def label_size(title, width, height):
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QFont, QFontMetricsF

    box = QRectF(0, 0, width, height)
    font = QFont("DejaVu Sans")
    font.setBold(True)
    for size in range(46, 4, -1):
        font.setPixelSize(size)
        bounds = QFontMetricsF(font).boundingRect(box, Qt.TextWordWrap, title)
        if bounds.width() <= width and bounds.height() <= height:
            return size
    return 5


def diagram(text, frames, vertical=False):
    nodes = labels(text)
    count = len(nodes)
    objects = []
    step = (960 if vertical else 1800) // count
    width, height = (900, step - 54) if vertical else (step - 68, 280)
    size = min(label_size(title, width - 28, height - 16) for title in nodes)
    for i, title in enumerate(nodes):
        x, y = (510, 60 + i * step) if vertical else (60 + i * step, 400)
        color = ("#16435d", "#096960", "#3a4b92")[i % 3]
        objects.append(
            dict(
                layer("Rectangle", "Stage " + str(i + 1)),
                x=x,
                y=y,
                w=width,
                h=height,
                color=color,
                length=frames,
            )
        )
        objects.append(
            dict(
                layer("Text", title),
                x=x + 10,
                y=y + 4,
                w=width - 20,
                h=height - 8,
                color="#ffffff",
                align="Center",
                size=size,
                length=frames,
            )
        )
        if i + 1 < count:
            ax, ay = (
                (x + width // 2 - 40, y + height)
                if vertical
                else (x + width, y + height // 2 - 52)
            )
            objects.append(
                dict(
                    layer("Text", "↓" if vertical else "→"),
                    x=ax,
                    y=ay,
                    w=80 if vertical else 68,
                    h=54 if vertical else 104,
                    color="#648da9",
                    align="Center",
                    size=44 if vertical else 60,
                    length=frames,
                )
            )
    return objects


def open_diagram(w):
    from PySide6.QtWidgets import (
        QComboBox,
        QDialog,
        QLabel,
        QLineEdit,
        QPlainTextEdit,
        QPushButton,
        QVBoxLayout,
    )

    from .assistant_ui import run

    w.stop()
    d = QDialog(w)
    d.setWindowTitle("AI Diagram Assistant")
    d.resize(690, 460)
    box = QVBoxLayout(d)
    box.addWidget(
        QLabel("Describe a process for local Qwen3 VL, or enter the steps yourself.")
    )
    prompt = QLineEdit(
        "Show how EEG data moves from electrodes to a frequency spectrum."
    )
    box.addWidget(prompt)
    generate_button = QPushButton("Draft steps locally")
    box.addWidget(generate_button)
    box.addWidget(
        QLabel("Check the science and edit the labels before inserting. Use 2–6 lines.")
    )
    steps = QPlainTextEdit(
        "Electrodes\nAmplification\nDigitization\nFiltering\nSpectrum"
    )
    box.addWidget(steps)
    direction = QComboBox()
    direction.addItems(["Left to right", "Top to bottom"])
    box.addWidget(direction)
    status = QLabel("Each shape, arrow and label becomes an editable layer.")
    box.addWidget(status)

    def draft():
        if prompt.text().strip():
            run(
                w,
                {"mode": "diagram_plan", "prompt": prompt.text()},
                lambda result, _: steps.setPlainText(result),
            )

    generate_button.clicked.connect(draft)

    def insert():
        try:
            objects = diagram(
                steps.toPlainText(), w.s["frames"], bool(direction.currentIndex())
            )
        except ValueError as exc:
            status.setText(str(exc))
            return
        w.before()
        w.layers.extend(objects)
        w.index = len(w.layers) - 1
        w.redraw()
        w.backup()
        d.accept()

    add = QPushButton("Insert diagram")
    add.setObjectName("primary")
    add.clicked.connect(insert)
    box.addWidget(add)
    d.exec()
    d.deleteLater()
