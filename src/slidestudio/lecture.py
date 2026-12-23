import shutil, subprocess
from .platform_support import media_tool
from . import pocket_voice, script_editor
from pathlib import Path
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox
from PySide6.QtGui import QImage
from PySide6.QtCore import Qt
from . import persistence as db, media
from .domain import layer
from .assistant_ui import run

voices = [
    "Echo (US English, default) • am_echo",
    *pocket_voice.LABELS,
    "Heart (US English) • af_heart",
    "Bella (US English) • af_bella",
    "Emma (UK English) • bf_emma",
    "Michael (US English) • am_michael",
    "George (UK English) • bm_george",
    "US English • am_adam",
    "US English • af_sky",
    "US English • af_nicole",
    "Spanish • ef_dora",
    "French • ff_siwis",
    "Italian • if_sara",
    "Portuguese • pf_dora",
]


def load_deck(w, folder, dest):
    data = db.read(folder / "manifest.json")
    if any(dest.iterdir()):
        raise ValueError("Please choose an empty project folder.")
    db.prepare(dest)
    for item in data["assets"].values():
        path = item["path"]
        with (folder / path).open("rb") as src, (dest / path).open("xb") as dst:
            shutil.copyfileobj(src, dst)
    db.check_assets(dest, data)
    db.write(dest / "manifest.json", data)
    w.reset(data, dest, True)


def open_deck(w):
    from .recording_folders import project_directory, selected_project_folder
    from .platform_support import LINUX, office_executable

    w.stop()
    path = QFileDialog.getOpenFileName(
        w,
        "Create lecture from slides",
        "",
        "Slides (*.pdf *.pptx *.ppt *.PDF *.PPTX *.PPT)",
    )[0]
    if not path or not w.confirm():
        return
    editable = False
    if Path(path).suffix.lower() != ".pdf":
        choice, ok = QInputDialog.getItem(
            w,
            "PowerPoint",
            "Import style",
            [
                "Rendered pages • preserve appearance (LibreOffice)",
                "Editable objects • simplified",
            ],
            0 if LINUX or office_executable() else 1,
            False,
        )
        if not ok:
            return
        editable = choice.startswith("Editable")
        if not LINUX and not editable and not office_executable():
            return w.error("Install LibreOffice to render the deck, or choose Editable objects.")
    try:
        parent = project_directory(w.workspace)
    except (OSError, ValueError) as exc:
        return w.error(exc)
    name = QFileDialog.getExistingDirectory(w, "Choose a folder for your new lecture", str(parent))
    if not name:
        return
    dest = Path(name)
    if dest.resolve() != parent.resolve() and any(dest.iterdir()):
        return w.error("Create an empty folder in the folder picker.")
    run(
        w,
        dict(mode="deck", path=path, editable=editable),
        lambda _, folder: load_deck(
            w, folder, selected_project_folder(parent, dest, Path(path).stem)
        ),
    )


def add_voices(w, targets, folder, voice, results=None, captions=True, reveal=True):
    apply_voices(w, targets, folder, voice, results, captions, reveal)
    w.refresh()


def apply_voices(w, targets, folder, voice, results=None, captions=True, reveal=True):
    from .speech import tail_frames
    from .personal_voice import VOICE

    staged = {"assets": {}}
    clips = []
    label = "My voice" if voice == VOICE else "Narrator • " + voice
    for j, s in enumerate(targets):
        path = folder / f"Voice-{j + 1}.wav"
        meta = media.probe(path)
        key = db.ingest(w.root, path, staged, meta)
        obj = media.clip(meta, key, label, 0)
        obj.update(
            narration=True,
            speech=w.data.get("speech", {}),
            script=results[j]["script"] if results else s["notes"],
            voice=voice,
        )
        from .delivery import opening, context

        obj["opening"] = (
            results[j].get("opening", "")
            if results
            else opening(obj["script"], obj["speech"], voice, **context(w.data, s))
        )
        clips.append(obj)
    if hasattr(w, "before"):
        w.before()
    w.data["assets"].update(staged["assets"])
    for idx, (s, o) in enumerate(zip(targets, clips)):
        if results and s.get("notes", "") != o["script"]:
            s["previous_notes"] = s.get("notes", "")
            s["notes"] = o["script"]
        keep = [
            item
            for item in s["layers"]
            if not item.get("narration") and not item.get("auto")
        ]
        for item in keep:
            item.pop("reveals", None)
        # Static full-slide objects follow narration. Preserve timed clips and animations.
        full = {
            item["id"]
            for item in keep
            if item.get("deck")
            or (
                item["kind"] in ("Text", "Rectangle", "Ellipse", "Image")
                and item["start"] == 0
                and item["length"] == s["frames"]
                and not any(
                    item.get(k)
                    for k in (
                        "locked",
                        "keys",
                        "animation",
                        "anim",
                        "motion",
                        "caption",
                        "keyframes",
                    )
                )
            )
        }
        s["frames"] = max(
            [o["length"] + tail_frames(s, w.data)]
            + [
                item["start"] + item["length"]
                for item in keep
                if item["id"] not in full
            ]
        )
        for item in keep:
            if item["id"] in full:
                item["length"] = max(1, s["frames"] - item["start"])
        s["layers"] = keep + [o]
        if results:
            from .production import decorate

            decorate(s, o, results[idx], captions, reveal)


def narrate(w, batch=False):
    w.stop()
    if not batch:
        text, ok = script_editor.edit(
            w,
            "Narration • " + w.s["title"],
            "Script for this slide",
            w.s.get("notes", ""),
        )
        if not ok:
            return
        if text != w.s.get("notes", ""):
            w.before()
            w.s["notes"] = text
            w.redraw()
        if not text.strip():
            return
    targets = [s for s in (w.slides if batch else [w.s]) if s.get("notes", "").strip()]
    if not targets:
        return w.error("Add speaker notes using Lecture → Edit script first.")
    if any(o.get("narration") and o["locked"] for s in targets for o in s["layers"]):
        return w.error("Unlock the existing narrator track first.")
    count = sum(any(o.get("narration") for o in s["layers"]) for s in targets)
    if batch or count:
        if (
            QMessageBox.question(
                w,
                "Narrate slides",
                f"Generate {len(targets)} tracks and replace generated narration on {count} slides? Other audio will still play.",
            )
            != QMessageBox.Yes
        ):
            return
    v, ok = QInputDialog.getItem(
        w, "Narration", "Voice", voices, w.narrator.voice.currentIndex(), False
    )
    if not ok:
        return
    from .delivery import context

    voice = v.split()[-1]
    run(
        w,
        dict(
            mode="batch",
            speech=w.data.get("speech", {}),
            voice=voice,
            scripts=[s["notes"] for s in targets],
            contexts=[context(w.data, s) for s in targets],
        ),
        lambda _, folder: add_voices(w, targets, folder, voice),
    )


def setup(w):
    menu = w.menuBar().addMenu("Lecture")
    w.action("Open deck", lambda: open_deck(w), "Ctrl+Shift+O")
    w.action("Narrate", lambda: narrate(w), "Ctrl+Shift+N")
    menu.addAction("New from PowerPoint or Beamer PDF…", lambda: open_deck(w))

    def notes():
        w.stop()
        text, ok = script_editor.edit(
            w, "Speaker notes", w.s["title"], w.s.get("notes", "")
        )
        if ok and text != w.s.get("notes", ""):
            w.before()
            w.s["notes"] = text
            w.redraw()

    menu.addAction("Edit script…", notes)
    menu.addAction("Narrate this slide…", lambda: narrate(w))
    menu.addAction("Narrate all slides with scripts…", lambda: narrate(w, True))

    def record():
        from .capture import record

        w.seek(0)
        record(w)

    menu.addAction("Record from start of slide…", record)
    menu.addAction("Export slide, range or lecture…", w.publish)

    def formula(latex=False):
        w.stop()
        old = w.obj if w.obj and w.obj.get("formula") else None
        if old and old["locked"]:
            return w.error("Unlock the equation first.")
        from .slide_controls import equation_editor

        expr, ok = equation_editor(w, latex, old["formula"] if old else "E=hf")
        if not ok or not expr.strip():
            return

        def done(_, folder):
            path = folder / "formula.png"
            im = QImage(str(path))
            size = im.size().scaled(1300, 260, Qt.KeepAspectRatio)
            key = db.ingest(w.root, path, w.data, {})
            o = old or layer("Image", "Equation")
            w.before()
            o.update(
                asset=key,
                formula=expr,
                latex=bool(latex),
                w=size.width(),
                h=size.height(),
            )
            if not old:
                o.update(length=w.s["frames"])
                w.layers.append(o)
                w.index = len(w.layers) - 1
            w.redraw()

        run(w, dict(mode="latex" if latex else "math", formula=expr), done)

    menu.addAction("Insert or edit equation…", lambda: formula(False))
    menu.addAction("LaTeX", lambda: formula(True))

    def sound(clean):
        w.stop()
        o = w.obj
        if not o or o["kind"] != "Audio" or o["locked"]:
            return w.error("Select an unlocked audio layer. Detach video audio first.")

        def done(peaks, folder):
            key = o["asset"]
            if clean:
                path = folder / "Clean.wav"
                key = db.ingest(w.root, path, w.data, media.probe(path))
                w.before()
                o.update(asset=key, text="Clean • " + o["text"])
            proxy = w.root / "proxies" / (w.data["assets"][key]["sha256"] + ".peaks")
            db.prepare(w.root)
            if not proxy.exists() and not proxy.is_symlink():
                with proxy.open("xb") as f:
                    f.write(bytes(min(255, x // 128) for x in peaks))
            w.peaks[key] = bytes(min(255, x // 128) for x in peaks)
            w.redraw()

        run(
            w,
            dict(
                mode="sound",
                path=str(w.root / w.data["assets"][o["asset"]]["path"]),
                clean=clean,
            ),
            done,
        )

    menu.addAction("Show waveform", lambda: sound(False))
    menu.addAction("Reduce background noise", lambda: sound(True))

    def science():
        w.stop()
        prompt, ok = QInputDialog.getText(
            w,
            "Scientific animation",
            "Describe a sine wave, two frequencies or a decaying oscillation",
        )
        if ok and prompt:
            run(
                w,
                dict(mode="science", prompt=prompt),
                lambda name, folder: w.attach(
                    folder / (name + ".mp4"), 0, new_slide=True
                ),
            )

    menu.addAction("Create Manim slide…", science)

    def diagnose():
        from .capture import devices

        try:
            available = devices("1280x720")
            enc = subprocess.check_output(
                [media_tool("ffmpeg"), "-hide_banner", "-encoders"], text=True
            )
            msg = [
                f"{k} • " + (", ".join(v) or "No inputs detected")
                for k, v in available.items()
            ]
            msg += [
                f"{k} • " + ("found" if k in enc else "missing")
                for k in ["libx264", "aac"]
            ]
            msg.append(
                f"Free storage • {shutil.disk_usage(w.root).free / 2**30:.1f} GiB"
            )
            msg.append(
                "Detection only. Make a test recording to check access and sync."
            )
            QMessageBox.information(w, "Recording diagnostics", "\n".join(msg))
        except Exception as e:
            w.error(e)

    menu.addAction("Recording diagnostics", diagnose)
