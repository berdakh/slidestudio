import os, shutil, subprocess
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox
from PySide6.QtGui import QImage
from PySide6.QtCore import Qt
from . import persistence as db, media, script_editor
from .domain import layer
from .assistant_ui import run

voices = [
    "US English • af_heart",
    "US English • af_bella",
    "US English • am_adam",
    "US English • am_echo",
    "UK English • bf_emma",
    "Spanish • ef_dora",
    "French • ff_siwis",
    "Italian • if_sara",
    "Portuguese • pf_dora",
    "US English • af_sky",
    "US English • af_nicole",
    "UK English • bm_george",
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
                "Rendered pages • LibreOffice",
                "Editable text, pictures, tables and basic shapes",
            ],
            0,
            False,
        )
        if not ok:
            return
        editable = choice.startswith("Editable")
    name = QFileDialog.getExistingDirectory(
        w, "Choose an empty folder for your new lecture"
    )
    if not name:
        return
    dest = Path(name)
    if any(dest.iterdir()):
        return w.error("Create an empty folder in the folder picker.")
    run(
        w,
        dict(mode="deck", path=path, editable=editable),
        lambda _, folder: load_deck(w, folder, dest),
    )


def add_voices(w, targets, folder, voice, results=None, captions=True, reveal=True):
    apply_voices(w, targets, folder, voice, results, captions, reveal)
    w.refresh()


def apply_voices(w, targets, folder, voice, results=None, captions=True, reveal=True):
    """Prepare, validate and publish the entire batch before touching live slides."""
    targets = list(targets)
    if not targets:
        return
    if results is not None and len(results) != len(targets):
        raise ValueError("Narration result count does not match the selected slides.")
    target_ids = {id(s) for s in targets}
    if len(target_ids) != len(targets) or not target_ids.issubset(
        {id(s) for s in w.data["slides"]}
    ):
        raise ValueError("Narration targets are no longer in the active lecture.")

    db.prepare(w.root)
    staged = {"assets": {}}
    replacements = {}
    # Private same-filesystem staging also cleans a partly copied file if ingest fails.
    with TemporaryDirectory(prefix=".narration-", dir=w.root) as work:
        staging = Path(work)
        for j, target in enumerate(targets):
            path = folder / f"Voice-{j + 1}.wav"
            meta = media.probe(path)
            if not meta["audio"] or meta["width"]:
                raise ValueError("Narration output must be an audio file.")
            key = db.ingest(staging, path, staged, meta)
            o = media.clip(meta, key, "Narrator • " + voice, 0)
            s = deepcopy(target)
            o.update(
                narration=True,
                speech=deepcopy(w.data.get("speech", {})),
                script=results[j]["script"] if results is not None else s["notes"],
                voice=voice,
            )
            if results is not None and s.get("notes", "") != o["script"]:
                s["previous_notes"] = s.get("notes", "")
                s["notes"] = o["script"]
            keep = [
                item
                for item in s["layers"]
                if not item.get("narration") and not item.get("auto")
            ]
            for item in keep:
                item.pop("reveals", None)
            s["frames"] = max(
                [o["length"] + 12]
                + [item["start"] + item["length"] for item in keep if not item.get("deck")]
            )
            for item in keep:
                if item.get("deck"):
                    item["length"] = max(1, s["frames"] - item["start"])
            s["layers"] = keep + [o]
            if results is not None:
                from .production import decorate

                decorate(s, o, results[j], captions, reveal)
            replacements[id(target)] = s

        if staged["assets"].keys() & w.data["assets"].keys():
            raise ValueError("Narration asset ID collision.")
        db.validate(dict(
            w.data,
            assets={**w.data["assets"], **staged["assets"]},
            slides=[replacements.get(id(s), s) for s in w.data["slides"]],
        ))
        installed = []
        try:
            for entry in staged["assets"].values():
                dest = w.root / entry["path"]
                # Never overwrite any existing asset, even on an ID/path collision.
                os.link(staging / entry["path"], dest)
                installed.append(dest)
            if hasattr(w, "before"):
                w.before()
        except BaseException:
            # Delete only the paths created by this invocation, not existing media.
            for dest in installed:
                dest.unlink(missing_ok=True)
            raise

        w.data["assets"].update(staged["assets"])
        for target in targets:
            # Preserve slide identity for the editor and headless course builder.
            target.clear()
            target.update(replacements[id(target)])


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
    v, ok = QInputDialog.getItem(w, "Narration", "Voice", voices, 0, False)
    if not ok:
        return
    voice = v.split()[-1]
    run(
        w,
        dict(
            mode="batch",
            speech=w.data.get("speech", {}),
            voice=voice,
            scripts=[s["notes"] for s in targets],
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
                ["ffmpeg", "-hide_banner", "-encoders"], text=True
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
