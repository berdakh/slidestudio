"""Offline queue. Never modify an input deck or a prior published lecture."""

import json, hashlib, shutil, tempfile, math, uuid
from pathlib import Path
from types import SimpleNamespace
from copy import deepcopy
from . import (
    persistence as db,
    production as prod,
    publishing,
    tools,
    lecture,
    authoring,
    ai,
    speech,
)
from .domain import layer, duplicate

LANG = {
    "a": "English",
    "b": "English",
    "e": "Spanish",
    "f": "French",
    "i": "Italian",
    "p": "Brazilian Portuguese",
}
TERMS = "EEG = E E G\nBCI = B C I\nfMRI = functional M R I\nMNE-Python = M N E Python\nHz = hertz\nμV = microvolts"


def digest(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def fingerprint(s, data, settings):
    layers = []
    for o in s["layers"]:
        if o.get("auto") or o.get("narration"):
            continue
        layerdata = {k: v for k, v in o.items() if k not in ("id", "asset", "reveals")}
        if o["asset"]:
            layerdata["content"] = data["assets"][o["asset"]]["sha256"]
        layers.append(layerdata)
    return digest(
        [
            1.7,
            settings,
            s.get("title"),
            s.get("notes", ""),
            s.get("source_text"),
            s.get("bg"),
            s.get("markers"),
            s.get("dip"),
            s.get("frames"),
            layers,
        ]
    )


def diagram(prompt, frames):
    from .ink import annotation

    names = {
        "Periodic signal": "sine wave periodic oscillation sinusoidal signal",
        "Damped oscillation": "decay exponential damped oscillation",
        "Superposition": "sum of two frequencies adding signals superposition",
    }
    names.update(
        {
            "EEG alpha burst": "EEG alpha rhythm burst ten hertz electroencephalogram",
            "Event-related potential": "ERP evoked response P300 event related potential",
            "Frequency response": "bandpass filter frequency response passband gain",
            "Chirp": "increasing frequency sweep chirp",
            "Amplitude modulation": "carrier amplitude modulation envelope",
            "Gaussian pulse": "gaussian bell curve pulse",
            "Square wave": "square wave digital switching",
            "Exponential decay": "exponential decay without oscillations",
            "Logistic growth": "logistic sigmoid growth saturation",
        }
    )
    choice = prompt if prompt in names else ai.animate(prompt, names)
    points = []
    for n in range(481):
        t = n / 120
        y = math.sin(2 * math.pi * t)
        if choice == "EEG alpha burst":
            y = math.sin(20 * math.pi * t) * (0.12 + 0.85 * math.exp(-2 * (t - 2) ** 2))
        elif choice == "Event-related potential":
            y = (
                0.94 * math.exp(-5 * (t - 2) ** 2)
                - 0.45 * math.exp(-18 * (t - 1.32) ** 2)
                + 0.25 * math.exp(-24 * (t - 0.9) ** 2)
            )
        elif choice == "Frequency response":
            y = 1 / math.sqrt(1 + ((t - 2) / 0.8) ** 8)
        elif choice == "Damped oscillation":
            y *= math.exp(-0.7 * t)
        elif choice == "Superposition":
            y = 0.67 * y + 0.33 * math.sin(6 * math.pi * t)
        elif choice == "Chirp":
            y = math.sin(2 * math.pi * (0.25 * t + 0.55 * t * t))
        elif choice == "Amplitude modulation":
            y = (0.55 + 0.45 * math.cos(math.pi * t)) * math.sin(8 * math.pi * t)
        elif choice == "Gaussian pulse":
            y = math.exp(-4 * (t - 2) ** 2)
        elif choice == "Square wave":
            y = 0.82 if int(2 * t) % 2 == 0 else -0.82
        elif choice == "Exponential decay":
            y = math.exp(-t)
        elif choice == "Logistic growth":
            y = 1 / (1 + math.exp(-4 * (t - 2)))
        points.append(
            [round(n * min(120, frames - 1) / 480), 240 + n * 3, round(560 - 260 * y)]
        )
    axis = dict(
        layer("Rectangle", "Baseline"),
        x=200,
        y=559,
        w=1520,
        h=3,
        color="#6383a8",
        length=frames,
    )
    trace = dict(
        annotation("Pen", 0, 0, 0),
        points=points,
        text=choice,
        length=frames,
        color="#44ddca",
    )
    return choice, [
        dict(
            layer(text=choice),
            x=190,
            y=70,
            h=140,
            size=74,
            color="#ffffff",
            length=frames,
        ),
        axis,
        trace,
    ]


def whisper_cues(s, clip, path, size):
    segments = ai.transcribe(path, 0, clip["length"], size)
    if not segments:
        raise ValueError("Whisper found no speech. Try script captions.")
    last = 0
    for a, b, line in segments:
        a = max(a, last)
        b = min(b, clip["length"])
        if a >= b or not line.strip():
            continue
        s["layers"].append(
            dict(
                layer("Text", line.strip()),
                auto=True,
                caption=True,
                whisper=size,
                start=a,
                length=b - a,
                x=105,
                y=883,
                w=1710,
                h=152,
                size=44,
                color="#ffffff",
            )
        )
        last = b
    if not last:
        raise ValueError("No usable Whisper cues.")
    clip["subtitled"] = True


def load(source, work, editable):
    path = Path(source["path"]).resolve()
    if "data" in source or path.name == "manifest.json":
        d = deepcopy(source["data"]) if "data" in source else db.read(path)
        root = path.parent
        db.check_assets(root, d)
    else:
        root = work / "import"
        root.mkdir()
        tools.deck(root, path, editable and path.suffix.lower() != ".pdf")
        d = db.read(root / "manifest.json")
    return SimpleNamespace(root=root, data=d)


def copy_assets(d, src, dest):
    db.prepare(dest)
    keys = {o["asset"] for s in d["slides"] for o in s["layers"] if o["asset"]}
    for key in keys:
        entry = d["assets"][key]
        path = entry["path"]
        target = dest / path
        if not target.exists():
            shutil.copyfile(src / path, target)
    d["assets"] = {k: v for k, v in d["assets"].items() if k in keys}


def reusable(previous):
    if not previous:
        return {}
    try:
        old = db.read(previous / "manifest.json")
        db.check_assets(previous, old)
        groups = {}
        for s in old["slides"]:
            if "build_key" in s and s.get("sealed") == seal(s):
                groups.setdefault(s["build_key"], []).append((old, s))
        return groups
    except (OSError, ValueError, TypeError, KeyError):
        return {}


def seal(s):
    return digest({k: v for k, v in s.items() if k != "sealed"})


def build(
    source,
    work,
    dest,
    previous,
    voice,
    speech_settings,
    captions="script",
    focus=True,
    seconds=20,
    redraft=False,
    editable=False,
    height=720,
    reuse=True,
    guidance="",
    movie=True,
    zoom=False,
    moodle=False,
):
    from .export import export

    from . import director

    if moodle and (not movie or captions == "off"):
        raise ValueError("Moodle delivery requires video and captions.")
    speech.glossary(speech_settings.get("terms", ""))
    w = load(source, work, editable)
    d = w.data
    d["speech"] = speech_settings
    settings = [
        voice,
        speech_settings,
        captions,
        focus,
        seconds,
        redraft,
        guidance,
        zoom,
    ]
    cached = reusable(previous) if reuse else {}
    pages = []
    targets = []
    used = []
    rebuilt = []
    for i, s in enumerate(d["slides"]):
        key = fingerprint(
            s,
            d,
            [
                *settings,
                speech.PAUSES,
                speech.tail_frames(s, d),
                i if speech_settings.get("teaching") else None,
                s.get("teaching_openings"),
                s.get("pointer_targets") if focus else None,
            ],
        )
        s["build_key"] = key
        if cached.get(key):
            old, saved = cached[key].pop(0)
            copy = deepcopy(saved) if saved["id"] == s["id"] else duplicate(saved)
            copy["id"] = s["id"]
            copy["sealed"] = seal(copy)
            for o in copy["layers"]:
                if o["asset"]:
                    k = o["asset"]
                    entry = old["assets"][k]
                    path = entry["path"]
                    if not (dest / path).exists():
                        shutil.copyfile(previous / path, dest / path)
                    d["assets"][k] = entry
            d["slides"][i] = copy
            used.append(i + 1)
            continue
        script = "" if redraft else s.get("notes", "")
        page = dict(
            script=script,
            anchors=prod.regions(s),
            index=i,
            overrides=s.get("teaching_openings"),
            targets=s.get("pointer_targets"),
        )
        if not script.strip():
            page.update(authoring.snapshot(w, s, work / f"slide{i}.png"))
        pages.append(page)
        targets.append(s)
        rebuilt.append(i + 1)
    print(f"{len(used)} reused • {len(targets)} to narrate", flush=True)
    if pages:
        results = prod.produce(
            work,
            pages,
            voice,
            speech_settings,
            focus,
            language=LANG[voice[0]],
            seconds=seconds,
            audience="university students",
            guidance=guidance,
        )
        # Only sources still referenced by the rebuilt slides need copying.
        for s in targets:
            s["layers"] = [
                o for o in s["layers"] if not o.get("auto") and not o.get("narration")
            ]
        copy_assets(d, w.root, dest)
        w.root = dest
        lecture.apply_voices(
            w, targets, work, voice, results, captions == "script", True
        )
        for s in targets:
            clip = next(o for o in s["layers"] if o.get("narration"))
            if captions in ("whisper", "small"):
                print("Whisper • " + s["title"][:80], flush=True)
                whisper_cues(
                    s, clip, dest / d["assets"][clip["asset"]]["path"], captions
                )
            if zoom:
                director.direct(s)
            s["sealed"] = seal(s)
    copy_assets(d, w.root, dest)
    db.check_assets(dest, d)
    db.write(dest / "manifest.json", d)
    (dest / "lecture.srt").write_text(publishing.subtitles(d))
    (dest / "chapters.txt").write_text(publishing.timestamps(d))
    (dest / "scripts.txt").write_text(
        "\n\n".join(
            f"{i}. {s['title']}\n{s.get('notes', '')}"
            for i, s in enumerate(d["slides"], 1)
        )
    )
    report = dict(
        slides=len(d["slides"]),
        reused=used,
        generated=rebuilt,
        voice=voice,
        language=LANG[voice[0]],
        captions=captions,
        frames=sum(s["frames"] for s in d["slides"]),
    )
    if movie:
        print("Rendering " + d["title"][:70], flush=True)
        export(d, dest, dest / "lecture.mp4", height)
        if moodle:
            director.deliver(dest, d)
    db.atomic_text(dest / "build.json", json.dumps(report, indent=2))
    return report


def produce_course(folder, sources, output, voices, **options):
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    base = Path(output).resolve()
    if not base.is_dir():
        raise ValueError("Choose an existing course folder")
    results = []
    for n, source in enumerate(sources, 1):
        for voice in voices:
            path = Path(source["path"]).resolve()
            name = path.parent.name if path.name == "manifest.json" else path.stem
            prefix = f"{name[:56]}-{digest(str(path))[:8]}-{voice}"
            print(f"Lecture {n} of {len(sources)} • {name} • {voice}", flush=True)
            try:
                if voice not in [v.split()[-1] for v in lecture.voices]:
                    raise ValueError("Unknown narrator")
                prior = max(
                    (
                        p
                        for p in base.iterdir()
                        if p.name.startswith(prefix + "-")
                        and not p.is_symlink()
                        and (p / "build.json").is_file()
                    ),
                    key=lambda p: (p / "build.json").stat().st_mtime_ns,
                    default=None,
                )
                with tempfile.TemporaryDirectory(dir=folder) as tmp:
                    work = Path(tmp)
                    dest = work / "project"
                    db.prepare(dest)
                    config = dict(options)
                    if voice != voices[0]:
                        config["redraft"] = True
                    info = build(source, work, dest, prior, voice, **config)
                    target = base / (prefix + "-" + uuid.uuid4().hex[:10])
                    if target.exists():
                        raise FileExistsError("Output already exists")
                    shutil.move(str(dest), str(target))

                    results.append(dict(info, path=str(target)))
            except Exception as exc:
                results.append(dict(error=str(exc)[:600], path=str(path), voice=voice))
    return results
