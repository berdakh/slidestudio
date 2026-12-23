"""The automatic pointer: a dot that glides to what the narrator is talking about, with a soft highlight behind it."""

import re

COLOR = "#ffd54a"
GLIDE = 16  # frames
FADE = 8
REST = 150  # after this many frames without a target the pointer appears afresh instead of gliding
COMMON = set(
    "the a an is are was be to of in on it its this that these and or so but we you i for with as at by not do does "
    "one two will can your our they he she if then from now have has what which how there here all no just only more "
    "than when into out up".split()
)


def refine(scores, lines, labels):
    """Pick a label index per line, or -1. A pointer in the wrong place is worse than none, so doubtful lines get none.

    Meaning alone is weak on slides full of numbers. Words and numbers that are both on the slide and spoken count extra.
    """
    from .speech import academic, plain

    def words(text):
        return re.findall(r"[^\W\d_]+", academic(text).lower())

    label_words = [words(label) for label in labels]
    result = []
    for line, row in zip(lines, scores):
        spoken = words(plain(line))
        text = " " + " ".join(spoken) + " "
        ranked = []
        for j, (label, parts) in enumerate(zip(labels, label_words)):
            useful = {word for word in parts if word not in COMMON}
            score = float(row[j])
            exact = bool(parts) and " " + " ".join(parts) + " " in text
            if re.fullmatch(r"\s*\d{1,2}\s*", label) and not exact:
                continue  # page and step numbers
            if useful and exact:
                full = len(useful) > 1 or re.search(r"\d", label)
                score += 0.5 if full else 0.3
            elif useful:
                score += 0.3 * len(useful & set(spoken)) / len(useful)
            ranked.append((score, j))
        ranked.sort(reverse=True)
        sure = ranked and ranked[0][0] > 0.6
        clear = len(ranked) < 2 or ranked[0][0] - ranked[1][0] > 0.05
        result.append(ranked[0][1] if sure and clear else -1)
    return result


def boxes(slide):
    """[x, y, w, h] for each item of production.regions(slide), in the same order. None if its size is unknown."""
    result = []
    for o in slide["layers"]:
        if (
            o.get("auto")
            or o.get("narration")
            or o["hidden"]
            or o.get("caption")
            or o["kind"] not in ("Image", "Text")
        ):
            continue
        if o.get("regions"):
            for _, x, y, *size in o["regions"]:
                if len(size) != 2:
                    result.append(None)
                    continue
                w, h = size[0] * o["w"], size[1] * o["h"]
                result.append(
                    [o["x"] + x * o["w"] - 10, o["y"] + y * o["h"] - h / 2 - 7, w + 20, h + 14]
                )
        elif o["kind"] == "Text":
            lines = o["text"].splitlines()
            for i, line in enumerate(lines):
                if line.strip():
                    middle = o["y"] + o["h"] / 2 + (i - (len(lines) - 1) / 2) * o["size"] * 1.17
                    result.append([o["x"] - 10, middle - o["size"] * 0.65, o["w"] + 20, o["size"] * 1.3])
        elif not o.get("deck") or not o["locked"]:
            result.append([o["x"] - 10, o["y"] - 10, o["w"] + 20, o["h"] + 20])
    return result


def visible(box):
    x, y = max(0, box[0]), max(0, box[1])
    right, bottom = min(1920, box[0] + box[2]), min(1080, box[1] + box[3])
    return [round(x), round(y), max(1, round(right - x)), max(1, round(bottom - y))]


def place(slide, clip, times, picks, anchors):
    """Replace the slide's automatic pointer. ``times`` are sample positions, ``picks`` indexes into ``anchors``."""
    from .domain import layer
    from .ink import annotation

    slide["layers"] = [o for o in slide["layers"] if not o.get("pointer")]
    areas = boxes(slide)
    if len(areas) != len(anchors):
        areas = [None] * len(anchors)
    runs = []
    for i, (first, last) in enumerate(times):
        if i >= len(picks) or not 0 <= picks[i] < len(anchors):
            continue
        following = times[i + 1][0] if i + 1 < len(times) else last
        a, b = round(first / 800), min(clip["length"], round(max(last, following) / 800))
        if a >= b:
            continue
        if runs and runs[-1][2] == picks[i] and a <= runs[-1][1] + 1:
            runs[-1][1] = b  # still on the same thing
        else:
            runs.append([a, b, picks[i]])
    before = None
    for a, b, pick in runs:
        label, _, _, x, y = anchors[pick]
        name = "Focus • " + label[:42]
        fade = min(FADE, (b - a) // 2)
        if areas[pick]:
            x0, y0, w, h = visible(areas[pick])
            slide["layers"].append(
                dict(
                    layer("Rectangle", name),
                    color=COLOR,
                    opacity=32,
                    x=x0, y=y0, w=w, h=h,
                    start=a,
                    length=b - a,
                    fade_in=fade,
                    fade_out=fade,
                    auto=True,
                    pointer=True,
                )
            )
        target = max(18, min(x - 26, 1900)), max(18, min(y, 1060))
        dot = annotation("Laser", a, *target)
        if before and a - before[1] <= REST and before[0] != target:
            (px, py), steps = before[0], min(GLIDE, b - a)
            dot["points"] = []
            for f in range(steps):
                u = f / max(1, steps - 1)
                u = u * u * (3 - 2 * u)
                dot["points"].append(
                    [f, round(px + (target[0] - px) * u), round(py + (target[1] - py) * u)]
                )
        slide["layers"].append(
            dict(
                dot,
                text=name,
                length=b - a,
                auto=True,
                pointer=True,
                fade_in=0 if before and a - before[1] <= 1 else min(4, (b - a) // 2),
            )
        )
        before = target, b


def remember(line_picks, lines, anchors):
    """{sentence: [label, which one of that label] or None}, kept on the slide so a new take uses the same targets."""
    labels = [a[0] for a in anchors]
    return {
        line: [labels[j], labels[:j].count(labels[j])] if j >= 0 else None
        for line, j in zip(lines, line_picks)
    }


def recall(targets, lines, anchors, picks):
    """Apply the lecturer's own choices over the automatic ones."""
    labels = [a[0] for a in anchors]
    picks = list(picks) or [-1] * len(lines)
    for i, line in enumerate(lines):
        if line not in targets:
            continue
        chosen = targets[line]
        if chosen is None:
            picks[i] = -1
            continue
        places = [j for j, label in enumerate(labels) if label == chosen[0]]
        if len(places) > chosen[1]:
            picks[i] = places[chosen[1]]
    return picks


def edit(w):
    """Review what the pointer shows during each sentence of the current slide."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QComboBox, QDialog, QGridLayout, QLabel, QScrollArea, QVBoxLayout, QWidget,
    )
    from . import authoring, production

    voices = [o for o in w.layers if o.get("narration")]
    if len(voices) != 1 or not voices[0].get("produced"):
        return w.error("Use Produce lecture first. The pointer follows its sentence timing.")
    clip = voices[0]
    lines = production.sentences(clip["script"])
    anchors = production.regions(w.s)
    if clip["script"] != w.s.get("notes", "") or len(lines) != len(clip["times"]):
        return w.error("Produce this slide again to refresh the voice and timing first.")
    if clip["start"] or clip["offset"]:
        return w.error("Move the narration back to the start of the slide first.")
    if not anchors:
        return w.error("This slide has no text the pointer can find.")
    picks = clip.get("picks") or []
    picks = [j if 0 <= j < len(anchors) else -1 for j in picks]
    picks += [-1] * (len(lines) - len(picks))
    d = QDialog(w)
    d.setWindowTitle("Pointer targets • " + w.s["title"])
    d.resize(900, 620)
    outer = QVBoxLayout(d)
    note = QLabel(
        "Choose what to highlight during each sentence. Automatic matching is often wrong, "
        "so check slides with numbers, formulas and tables."
    )
    note.setWordWrap(True)
    outer.addWidget(note)
    area = QScrollArea()
    area.setWidgetResizable(True)
    body = QWidget()
    grid = QGridLayout(body)
    grid.setColumnStretch(0, 3)
    grid.setColumnStretch(1, 2)
    names = ["No pointer"]
    for label, _, _, x, y in anchors:
        side = "left" if x < 640 else "middle" if x < 1280 else "right"
        names.append(f"{label[:60]}   ({side}, {round(y / 10.8)}% down)")
    choices = []
    for i, line in enumerate(lines):
        text = QLabel(f"{i + 1}.  {line}")
        text.setWordWrap(True)
        text.setTextFormat(Qt.PlainText)
        box = QComboBox()
        box.addItems(names)
        box.setCurrentIndex(picks[i] + 1)
        box.setAccessibleName(f"Pointer target for sentence {i + 1}")
        grid.addWidget(text, i, 0)
        grid.addWidget(box, i, 1)
        choices.append(box)
    grid.setRowStretch(len(lines), 1)
    area.setWidget(body)
    outer.addWidget(area, 1)
    outer.addWidget(authoring.buttons(d, "Apply"))
    if not d.exec():
        return
    picks = [box.currentIndex() - 1 for box in choices]
    w.before()
    w.s["pointer_targets"] = remember(picks, lines, anchors)
    clip.update(picks=picks, focus=any(j >= 0 for j in picks))
    place(w.s, clip, clip["times"], picks, anchors)
    w.refresh()
