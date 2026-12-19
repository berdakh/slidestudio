import json, tempfile
from . import script_editor
from pathlib import Path
from PySide6.QtCore import QProcess, Qt, QProcessEnvironment, QTimer, QElapsedTimer
from PySide6.QtWidgets import QInputDialog, QProgressDialog, QMessageBox
from .domain import layer
from .ai import effects, root
from .platform_support import LINUX, LINUX_ONLY, PORTABLE_TASKS, worker_arguments


def run(w, request, callback):
    mode = request["mode"]
    if not LINUX and mode not in PORTABLE_TASKS:
        return w.error(LINUX_ONLY)
    from .models import available
    from . import personal_voice

    name = {
        "presenter": "MODNet",
        "voice": "Kokoro",
        "batch": "Kokoro",
        "draft": "Qwen3 VL",
        "ink_math": "Qwen3 VL",
        "audit": "Whisper Tiny",
        "produce": "Kokoro",
        "motion": "MiniLM",
        "diagram": "MiniLM",
        "lab_match": "MiniLM",
        "science": "MiniLM",
        "captions": "Whisper Small"
        if request.get("size") == "small"
        else "Whisper Tiny",
    }.get(mode)
    personal = mode == "batch" and request.get("reference")
    if personal:
        name = None
        if not personal_voice.available():
            return w.error("Install Chatterbox from Use my voice first.")
    if mode == "audio_review" and request.get("speech"):
        name = "Whisper Tiny"
    if mode == "diagram_plan":
        name = "Qwen3 VL"
    if name and not available(name):
        from .professional import Manager

        manager = Manager(w)
        manager.log.setPlainText("Install " + name + " to continue.")
        manager.exec()
        if not available(name):
            return
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        (path / "request.json").write_text(json.dumps(request))
        label = "Reading handwriting locally…" if mode == "ink_math" else "Processing locally…"
        dialog = QProgressDialog(label, "Cancel", 0, 0, w)
        elapsed = QElapsedTimer()
        elapsed.start()
        timer = QTimer(dialog)
        timer.timeout.connect(lambda: dialog.setWindowTitle(
            f"SlideStudio • Local task • {elapsed.elapsed() // 1000} s"))
        timer.start(1000)
        dialog.setWindowTitle("SlideStudio • Local task")
        process = QProcess()
        env = QProcessEnvironment.systemEnvironment()
        python = None
        if personal:
            python = str(personal_voice.interpreter())
            env.insert("PYTHONPATH", str(Path(__file__).resolve().parent.parent))
            env.insert("HF_HUB_CACHE", str(personal_voice.runtime() / "models"))
        if getattr(w, "ai_device", "auto") == "cpu":
            env.insert("SLIDESTUDIO_AI", "cpu")
        process.setProcessEnvironment(env)
        if mode in ("course", "snapshots"):
            env.insert("QT_QPA_PLATFORM", "offscreen")
            process.setProcessEnvironment(env)
        if mode in ("draft", "produce", "audit", "course", "presenter", "batch", "deck"):
            process.readyReadStandardOutput.connect(
                lambda: dialog.setLabelText(
                    bytes(process.readAllStandardOutput())
                    .decode(errors="replace")
                    .strip()
                )
            )
        process.finished.connect(lambda *args: dialog.accept())
        program, arguments = worker_arguments(folder, python)
        process.start(program, arguments)
        if not process.waitForStarted():
            dialog.deleteLater()
            return w.error(process.errorString())
        accepted = dialog.exec()
        timer.stop()
        dialog.deleteLater()
        if not accepted:
            process.kill()
            process.waitForFinished()
            return
        try:
            if process.exitCode() != 0:
                error_path = path / "error.txt"
                detail = (
                    error_path.read_text(encoding="utf-8") if error_path.exists()
                    else bytes(process.readAllStandardError()).decode(errors="replace")
                )
                raise RuntimeError(detail[-700:] or "Local task failed.")
            callback(json.loads((path / "result.json").read_text()), path)
        except Exception as e:
            w.error(e)


def captions(w, segments):
    start = w.obj["start"]
    duration = min(w.obj["length"], w.s["frames"] - start)
    items = []
    for a, b, text in segments:
        a = max(0, a)
        b = min(duration, max(b, a + 1))
        if a >= b or not text:
            continue
        o = layer("Text", text)
        o.update(
            start=start + a,
            length=b - a,
            caption=True,
            x=105,
            y=864,
            w=1710,
            h=170,
            size=48,
            color="#ffffff",
        )
        items.append(o)
    if not items:
        return w.error("No speech recognized. Check your source and trim.")
    w.before()
    w.index = len(w.layers)
    w.layers.extend(items)
    w.t = items[0]["start"]
    w.redraw()


def apply_motion(w, effect):
    w.before()
    w.obj["motion"] = effect
    w.t = w.obj["start"]
    w.redraw()


def setup(w):
    menu = w.menuBar().addMenu("Local AI")

    def voice():
        w.stop()
        text, ok = script_editor.edit(
            w,
            "Kokoro",
            "Narration script",
            w.obj["text"] if w.obj and w.obj["kind"] == "Text" else "",
        )
        if not ok or not text.strip():
            return
        choice, ok = QInputDialog.getItem(
            w,
            "Voice",
            "Language and voice",
            [
                "US English • af_heart",
                "US English • af_bella",
                "US English • am_adam",
                "US English • am_echo",
                "UK English • bf_emma",
                "Spanish • ef_dora",
                "French • ff_siwis",
                "Italian • if_sara",
                "Portuguese (BR) • pf_dora",
            ],
            0,
            False,
        )
        if ok:
            run(
                w,
                dict(mode="voice", text=text, voice=choice.split()[-1]),
                lambda _, folder: w.attach(folder / "Narration.wav", w.t),
            )

    def speech():
        w.stop()
        o = w.obj
        if (
            not o
            or o.get("detached")
            or not w.data["assets"].get(o["asset"], {}).get("audio")
        ):
            return w.error("Select an audio track or video with attached audio.")
        frames = min(o["length"], w.s["frames"] - o["start"])
        if frames <= 0:
            return w.error("Clip is outside the slide.")
        model, ok = QInputDialog.getItem(
            w, "Whisper", "Multilingual transcription", ["Small", "Tiny"], 0, False
        )
        if not ok:
            return
        terms, ok = QInputDialog.getText(
            w, "Vocabulary", "Optional technical terms, e.g. EEG, cortical rhythms"
        )
        if not ok:
            return
        run(
            w,
            dict(
                mode="captions",
                size="small" if model == "Small" else "whisper",
                terms=terms,
                path=str(w.root / w.data["assets"][o["asset"]]["path"]),
                offset=o["offset"],
                frames=frames,
            ),
            lambda result, _: captions(w, result),
        )

    def motion(manual):
        w.stop()
        if not w.obj or w.obj["locked"] or w.obj["kind"] == "Audio":
            return w.error("Select an unlocked visual layer.")

        def choose(suggested):
            options = ["none", *effects]
            value, ok = QInputDialog.getItem(
                w,
                "Animation",
                "Confirm or change effect",
                options,
                options.index(suggested),
                False,
            )
            if ok:
                apply_motion(w, value)

        if manual:
            return choose(w.obj.get("motion", "none"))
        prompt, ok = QInputDialog.getText(
            w, "MiniLM • Motion", "Describe motion, e.g. pulse like a heartbeat"
        )
        if ok and prompt.strip():
            run(w, dict(mode="motion", prompt=prompt), lambda result, _: choose(result))

    menu.addAction("Narrate script…", voice)
    menu.addAction("Whisper captions for selected clip", speech)
    menu.addAction("Suggest animation…", lambda: motion(False))
    menu.addAction("Set or remove animation…", lambda: motion(True))
