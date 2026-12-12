from pathlib import Path
from slidestudio.domain import project, slide, layer
from slidestudio.persistence import write
import math

d = project()
d.update(title="Reading EEG", slides=[])
for i, (title, headline, sub) in enumerate(
    [
        ("Introduction", "Reading EEG", "A visual introduction to brain rhythms"),
        (
            "Frequency",
            "Count the cycles",
            "Frequency tells us how many cycles occur in one second.",
        ),
        ("Amplitude", "Compare the peaks", "Amplitude describes the size of a signal."),
    ]
):
    s = slide()
    s.update(title=title, bg="#10234a", frames=120)
    d["slides"].append(s)

    def add(text, x, y, w, h, size, color, kind="Text"):
        s["layers"].append(
            dict(
                layer(kind, text),
                x=x,
                y=y,
                w=w,
                h=h,
                size=size,
                color=color,
                length=120,
            )
        )

    add("NEUROSCIENCE     /     0" + str(i + 1), 130, 100, 1500, 80, 34, "#50e2ca")
    add(headline, 120, 220, 1720, 210, 142, "#ffffff")
    add(sub, 130, 430, 1700, 130, 49, "#c2d5fb")
    for j in range(65):
        amp = (
            round(
                (45 + 105 * (0.5 + 0.5 * math.sin(j * 0.26)))
                * (0.5 + 0.5 * math.cos(j * (1 if i == 1 else 0.52)))
            )
            + 5
        )
        add(
            "",
            135 + j * 25,
            790 - amp,
            10,
            2 * amp,
            30,
            "#58e1ce" if j < 34 else "#739bff",
            "Rectangle",
        )
write(Path("sample/manifest.json"), d)
