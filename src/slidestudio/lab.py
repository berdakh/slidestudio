"""Deterministic scientific illustrations and editable signal-analysis panels."""

from pathlib import Path
from .domain import layer, slide

BANDS = {"Delta": 2, "Theta": 6, "Alpha": 10, "Beta": 20, "Gamma": 40}
EXAMPLES = [
    "Alpha band extraction",
    "Sampling and aliasing",
    "Convolution",
    "Fourier series",
    "Action potential",
    "ECG cycle",
    "Gradient descent",
    "Gaussian distribution",
    "Linear regression",
    "Matrix rotation",
    "Neural activation",
] + [k + " rhythm" for k in BANDS]


def load(path, channel=1):
    import numpy as np

    path = Path(path)
    if path.stat().st_size > 32 * 1024**2:
        raise ValueError("Choose a signal file under 32 MiB.")
    if path.suffix.lower() == ".npy":
        a = np.load(path, allow_pickle=False, mmap_mode="r")
        if a.dtype.kind not in "iuf":
            raise ValueError("Expected real numeric samples.")
    else:
        with path.open(encoding="utf-8-sig") as f:
            line = f.readline()
            try:
                [float(x) for x in line.strip().split(",")]
            except ValueError:
                pass
            else:
                f.seek(0)
            a = np.loadtxt(f, delimiter=",", ndmin=2, max_rows=1000001)
    if a.ndim == 1:
        a = a[:, None]
    if a.ndim != 2 or not 1 <= channel <= a.shape[1]:
        raise ValueError("Choose an existing column. Use rows for samples.")
    if not 16 <= len(a) <= 1000000:
        raise ValueError("Use 16 to 1,000,000 samples.")
    x = np.array(a[:, channel - 1], dtype=float)
    if not np.isfinite(x).all():
        raise ValueError("Remove missing or infinite values first.")
    return x


def bandpass(x, rate, low, high):
    import numpy as np

    if not 0 < low < high < rate / 2:
        raise ValueError("Use 0 < low < high < half the sample rate.")
    freq = np.fft.rfftfreq(len(x), 1 / rate)
    spec = np.fft.rfft(x)
    mask = (freq >= low) & (freq <= high)
    return freq, abs(spec) / len(x), mask, np.fft.irfft(spec * mask, n=len(x))


def panel(title, series, frames, notes):
    import numpy as np
    from .ink import annotation

    s = dict(slide(), bg="#0c1e35", title=title, frames=frames, notes=notes)
    layers = s["layers"]

    def label(text, x, y, size, color="#f2f7ff", width=1620):
        layers.append(
            dict(
                layer("Text", text),
                x=x,
                y=y,
                w=width,
                h=size + 30,
                size=size,
                color=color,
                length=frames,
            )
        )

    label(title, 112, 38, 58)
    for i, (name, v, units) in enumerate(series):
        x = 110 + (i % 2) * 880
        y = 166 + (i // 2) * 338
        c = ["#69dccc", "#99baff", "#f7c375", "#71e6b1"][i]
        label(name, x, y, 34, c, 800)
        values = np.asarray(v, float)
        lo, hi = min(0, float(values.min())), max(0, float(values.max()))

        def ordinate(a):
            return y + 76 + round(157 * (hi - a) / max(1e-12, hi - lo))

        layers.append(
            dict(
                layer("Rectangle", "Zero"),
                x=x,
                y=ordinate(0),
                w=796,
                h=2,
                color="#496986",
                length=frames,
            )
        )
        # Retain local extrema even when a trace is much longer than the viewport.
        ids = range(len(values))
        if len(values) > 1500:
            ids = []
            for part in np.array_split(np.arange(len(values)), 750):
                ids.extend(
                    sorted(
                        [
                            int(part[values[part].argmin()]),
                            int(part[values[part].argmax()]),
                        ]
                    )
                )
        points = []
        for j in ids:
            fraction = int(j) / max(1, len(values) - 1)
            points.append(
                [
                    int((frames - 1) * (i + fraction) / 4),
                    x + round(796 * fraction),
                    ordinate(float(values[j])),
                ]
            )
        layers.append(
            dict(
                annotation("Pen", 0, x, y),
                text=name,
                lab_panel=i,
                points=points,
                length=frames,
                color=c,
                stroke=4,
            )
        )
        label(units, x, y + 238, 23, "#a6bacf", 830)
    return s


def create(name, seconds=15, path="", channel=1, rate=256, low=8, high=12):
    import numpy as np

    if not 2 <= seconds <= 120 or not 1 <= rate <= 1000000:
        raise ValueError("Invalid duration or sample rate")
    frames = seconds * 30
    t = np.arange(512) / 256
    sine = lambda f: np.sin(2 * np.pi * f * t)
    if path or name == EXAMPLES[0] or name.endswith(" rhythm"):
        if path:
            v = load(path, channel)
            title = f"{Path(path).stem[:30]}   /   Column {channel}"
        else:
            rate = 256
            f = BANDS.get(name.split()[0], 10)
            if name.endswith(" rhythm"):
                low, high = f - 1, f + 1
            v = (
                sine(f)
                + 0.38 * sine(55)
                + 0.24 * sine(1 if f != 2 else 25)
                + np.random.default_rng(7).normal(0, 0.12, len(t))
            )
            title = f"{name}   /   {low:g}–{high:g} Hz"
        hz, spectrum, mask, out = bandpass(v, rate, low, high)
        label = f"0 – {len(v) / rate:g} s     •     {rate} samples/s"
        axis = f"0 – {hz[-1]:g} Hz"
        info = f"The input is sampled at {rate} hertz. The spectrum shows its frequency components. We keep bins from {low:g} to {high:g} hertz. The inverse transform reconstructs the selected band."
        s = panel(
            title,
            [
                ("01   Input signal", v, label),
                ("02   Spectrum", spectrum, axis + "     •     |X[k]| / N"),
                (
                    "03   Ideal passband",
                    mask.astype(float),
                    axis + "     •     gain 0 or 1",
                ),
                ("04   Filtered signal", out, label + "     •     inverse FFT"),
            ],
            frames,
            info,
        )
        s["analysis"] = dict(
            rate=rate, low=low, high=high, samples=len(v), channel=channel
        )
        return s
    x = np.linspace(-3, 3, len(t))
    pulse = lambda a, w: np.exp(-(((x - a) / w) ** 2))
    ramp = np.linspace(0, 1, len(t))
    if name == "Sampling and aliasing":
        curves = [
            ("Input • 20 Hz", sine(20)),
            ("Sample times • 32 Hz", sine(20)[::8]),
            ("Alias • 12 Hz", -sine(12)),
            ("Sample error", (sine(20) + sine(12))[::8].round(8)),
        ]
    elif name == "Convolution":
        a = (abs(x) < 0.9).astype(float)
        b = pulse(0, 0.4)
        curves = [
            ("Pulse", a),
            ("Kernel", b),
            ("Pointwise product", a * b),
            ("Convolution", np.convolve(a, b / b.sum(), "same")),
        ]
    elif name == "Fourier series":
        curves = [
            (
                f"{n} odd harmonics",
                sum(4 / np.pi * sine(2 * k) / (k) for k in range(1, 2 * n, 2)),
            )
            for n in (1, 2, 4, 8)
        ]
    elif name in ("ECG cycle", "Action potential"):
        waves = (
            [
                pulse(-1.5, 0.26) * 0.2,
                pulse(-0.18, 0.09) * (-0.23)
                + pulse(0, 0.08)
                - 0.35 * pulse(0.16, 0.09),
                pulse(1.4, 0.55) * 0.3,
            ]
            if name == "ECG cycle"
            else [pulse(0, 0.29), -0.27 * pulse(0.6, 0.53), np.zeros(len(x))]
        )
        labels = (
            ["P wave", "QRS complex", "T wave", "Illustrative ECG"]
            if name == "ECG cycle"
            else ["Spike", "Undershoot", "Baseline", "Combined response"]
        )
        curves = list(zip(labels, waves + [sum(waves)]))
    elif name == "Gradient descent":
        steps = 3 * 0.75 ** np.arange(21)
        curves = [
            ("Loss • x²", x * x),
            ("Gradient • 2x", 2 * x),
            ("Parameter by step", steps),
            ("Loss by step", steps**2),
        ]
    elif name == "Gaussian distribution":
        curves = [
            (
                f"Standard deviation {a}",
                np.exp(-0.5 * (x / a) ** 2) / (a * np.sqrt(2 * np.pi)),
            )
            for a in (0.4, 0.7, 1, 1.5)
        ]
    elif name == "Linear regression":
        y = 2 * x + np.random.default_rng(3).normal(0, 0.5, len(x))
        fit = np.polyval(np.polyfit(x, y, 1), x)
        curves = [
            ("Observations", y),
            ("Least-squares fit", fit),
            ("Residuals", y - fit),
            ("Squared errors", (y - fit) ** 2),
        ]
    elif name == "Matrix rotation":
        curves = [
            ("Input x", 1 + ramp * 0),
            ("Input y", 0 * ramp),
            ("Rotated x • cos θ", np.cos(2 * np.pi * ramp)),
            ("Rotated y • sin θ", np.sin(2 * np.pi * ramp)),
        ]
    elif name == "Neural activation":
        curves = [
            ("Input", x),
            ("ReLU", np.maximum(0, x)),
            ("Sigmoid", 1 / (1 + np.exp(-x))),
            ("Tanh", np.tanh(x)),
        ]
    else:
        raise ValueError("Unknown illustration")
    return panel(
        name,
        [(k, v, "Illustrative • independently scaled") for k, v in curves],
        frames,
        "",
    )
