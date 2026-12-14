"""Geometry cleanup and frame-based replay for slide annotations."""

from itertools import accumulate, pairwise
from math import atan2, cos, dist, hypot, pi, sin


def lengths(points):
    return list(accumulate((dist(a, b) for a, b in pairwise(points)), initial=0))


def simplify(points, tolerance):
    """Find corners by splitting on the largest deviation from a segment."""
    a, b = points[0], points[-1]
    dx, dy = b[0] - a[0], b[1] - a[1]

    def deviation(p):
        t = max(
            0,
            min(
                1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1)
            ),
        )
        return dist(p, (a[0] + dx * t, a[1] + dy * t))

    error, i = max((deviation(p), i) for i, p in enumerate(points))
    if error <= tolerance or not 0 < i < len(points) - 1:
        return [a, b]
    return simplify(points[: i + 1], tolerance)[:-1] + simplify(points[i:], tolerance)


def geometry(points):
    x, y = zip(*points)
    left, right, top, bottom = min(x), max(x), min(y), max(y)
    w, h = right - left, bottom - top
    size = hypot(w, h)
    if size < 45 or lengths(points)[-1] > 4 * size:
        return
    a, b = points[0], points[-1]
    if dist(a, b) < 0.22 * size and min(w, h) > 24:
        cx, cy = (left + right) / 2, (top + bottom) / 2
        corners = [(left, top), (right, top), (right, bottom), (left, bottom)]
        if all(
            min(dist(p, c) for p in points) < 0.14 * min(w, h) for c in corners
        ) and all(
            min(abs(px - left), abs(px - right), abs(py - top), abs(py - bottom))
            < 0.14 * min(w, h)
            for px, py in points
        ):
            i = min(range(4), key=lambda j: dist(a, corners[j]))
            direction = (
                1
                if sum(
                    p[0] * q[1] - p[1] * q[0]
                    for p, q in zip(points, points[1:] + points[:1])
                )
                > 0
                else -1
            )
            return "Rectangle", [corners[(i + direction * k) % 4] for k in range(5)]
        if len(points) < 8 or any(
            abs(hypot((px - cx) * 2 / w, (py - cy) * 2 / h) - 1) > 0.28
            for px, py in points
        ):
            return
        angle = atan2((a[1] - cy) / h, (a[0] - cx) / w)
        sign = (
            1
            if sum(
                (p[0] - cx) * (q[1] - cy) - (p[1] - cy) * (q[0] - cx)
                for p, q in pairwise(points)
            )
            > 0
            else -1
        )
        if abs(w - h) < 0.12 * max(w, h):
            w = h = min(w, h)
        angles = [angle + sign * k * pi / 48 for k in range(97)]
        return "Circle" if w == h else "Ellipse", [
            (cx + w / 2 * cos(t), cy + h / 2 * sin(t)) for t in angles
        ]
    corners = simplify(points, max(4, size * 0.045))
    if len(corners) == 2 and dist(a, b) > 0.9 * size:
        dx, dy = b[0] - a[0], b[1] - a[1]
        return "Line", [
            a,
            (
                a[0] if abs(dx) < 0.07 * size else b[0],
                a[1] if abs(dy) < 0.07 * size else b[1],
            ),
        ]
    if len(corners) == 5:
        start, tip, l, back, r = corners
        length = dist(start, tip)
        if length < 0.7 * size or dist(back, tip) > 0.13 * size:
            return
        ux, uy = (tip[0] - start[0]) / length, (tip[1] - start[1]) / length

        def side(p):
            return (p[0] - tip[0]) * uy - (p[1] - tip[1]) * ux

        if side(l) * side(r) >= 0 or any(
            not 0.06 * size < dist(tip, p) < 0.52 * size
            or (p[0] - tip[0]) * ux + (p[1] - tip[1]) * uy >= 0
            for p in (l, r)
        ):
            return
        k = (dist(tip, l) + dist(tip, r)) * 0.45

        def wing(sign):
            return (
                tip[0] - k * ux + sign * 0.6 * k * uy,
                tip[1] - k * uy - sign * 0.6 * k * ux,
            )

        return "Arrow", [start, tip, wing(1), tip, wing(-1)]


def samples(points):
    out = [points[0]]
    for a, b in pairwise(points):
        count = max(1, round(dist(a, b) / 5))
        out.extend(
            (a[0] + (b[0] - a[0]) * i / count, a[1] + (b[1] - a[1]) * i / count)
            for i in range(1, count + 1)
        )
    return out


def straighten(o):
    result = geometry([(x, y) for _, x, y in o["points"]])
    if result:
        name, path = result
        path = samples(path)
        duration = o["points"][-1][0]
        o.update(
            text=name,
            points=[
                [round(duration * i / (len(path) - 1)), round(x), round(y)]
                for i, (x, y) in enumerate(path)
            ],
        )
        o.pop("pressure", None)


def replay(w):
    from PySide6.QtWidgets import QInputDialog

    w.stop()
    w.drawing.choose("Select")
    strokes = [
        o
        for o in w.layers
        if o["kind"] == "Ink"
        and o["tool"] in ("Pen", "Highlighter")
        and not (o["locked"] or o["hidden"] or o.get("recording") or o["offset"])
        and o["points"]
        and (o.get("replay") or not o["points"][-1][0])
    ]
    if not strokes:
        return w.statusBar().showMessage(
            "Draw with Pen or Highlighter first. Recorded ink already replays.", 6000
        )
    seconds, ok = QInputDialog.getDouble(
        w,
        "Ink Replay",
        "Seconds for all unlocked slide strokes, starting at the playhead",
        4,
        0.2,
        600,
        1,
    )
    if not ok:
        return
    paths = [
        samples([(x, y) for _, x, y in o["points"]])
        if len(o["points"]) < 3
        else [(x, y) for _, x, y in o["points"]]
        for o in strokes
    ]
    distances = [lengths(path) for path in paths]
    total = sum(d[-1] + 32 for d in distances) - 32
    frames = round(seconds * 30)
    w.before()
    w.s["frames"] = max(w.s["frames"], w.t + frames)
    cursor = 0
    for o, path, d in zip(strokes, paths, distances):
        times = [w.t + round((frames - 1) * (cursor + v) / (total or 1)) for v in d]
        start = times[0]
        end = max(o["start"] + o["length"], w.t + frames)
        if len(path) != len(o["points"]):
            o.pop("pressure", None)
        o.update(
            start=start,
            length=end - start,
            replay=True,
            points=[[t - start, round(x), round(y)] for t, (x, y) in zip(times, path)],
        )
        cursor += d[-1] + 32
    w.redraw()
    w.backup()
    w.toggle()
