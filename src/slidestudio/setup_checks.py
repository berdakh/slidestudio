"""Short local inference jobs, isolated so that each model releases its memory."""

import subprocess
import sys
import wave
from pathlib import Path

from .platform_support import media_tool
from . import ai


def check(name, folder):
    import numpy as np

    if name == "Runtime":
        from importlib import import_module

        import ctranslate2
        import onnxruntime

        for package in ("kokoro_onnx", "faster_whisper", "tokenizers"):
            import_module(package)
        return (
            "ONNX providers • "
            + ", ".join(onnxruntime.get_available_providers())
            + f" • Whisper CUDA devices • {ctranslate2.get_cuda_device_count()}"
        )
    speech = folder / "sample.wav"
    if name == "Kokoro":
        ai.narrate(
            "Welcome to this short lecture on signal processing.", "af_heart", speech
        )
        with wave.open(str(speech)) as wav:
            samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
            if len(samples) < 12000 or not samples.any():
                raise RuntimeError("Speech was empty or too short")
        return "Generated non-silent speech"
    if name.startswith("Whisper"):
        size = "small" if name == "Whisper Small" else "whisper"
        if speech.is_file():
            with wave.open(str(speech)) as wav:
                frames = round(wav.getnframes() * 30 / wav.getframerate())
            text = " ".join(
                row[2] for row in ai.transcribe(str(speech), 0, frames, size)
            )
            if not text.strip():
                raise RuntimeError("No transcript for the narration sample")
            return "Transcribed sample • " + text[:120]
        engine = ai.whisper_engine(size)
        list(engine.transcribe(np.zeros(16000, dtype="float32"), language="en")[0])
        raise RuntimeError(
            "Engine ran on silence. Install or repair Kokoro to test speech recognition."
        )
    if name == "MiniLM":
        result = ai.animate("fade in gradually")
        if result not in ai.effects:
            raise RuntimeError("Invalid animation result")
        return "Matched an animation • " + result
    if name == "MODNet":
        session = ai.session(ai.root / "modnet.onnx")
        matte = session.run(
            None, {"input": np.zeros((1, 3, 384, 384), dtype=np.float32)}
        )[0]
        if matte.shape[-2:] != (384, 384) or not np.isfinite(matte).all():
            raise RuntimeError("Invalid alpha mask")
        return "Produced a 384 × 384 mask"
    if name == "Qwen3 VL":
        from PIL import Image, ImageDraw

        from .writer import draft

        image = Image.new("RGB", (640, 360), "white")
        ImageDraw.Draw(image).text(
            (50, 120), "One second = 1000 milliseconds", fill="black", font_size=26
        )
        path = folder / "slide.png"
        image.save(path)
        script = draft(
            folder,
            [
                {
                    "title": "Time",
                    "image": str(path),
                    "text": "One second equals one thousand milliseconds.",
                }
            ],
            "students",
            "English",
            5,
        )
        if not script or not script[0].strip():
            raise RuntimeError("No script generated")
        return "Generated a teaching script"
    if name == "Manim":
        from .media import probe
        from .science import render

        key = render(folder, "sine wave", preset="sine")
        movie = folder / (key + ".mp4")
        if probe(movie)["frames"] < 120:
            raise RuntimeError("Manim animation incomplete")
        subprocess.run(
            [
                media_tool("ffmpeg"),
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-i",
                str(movie),
                "-f",
                "null",
                "-",
            ],
            check=True,
            timeout=45,
        )
        return "Rendered and decoded a 720p animation"
    raise ValueError(name)


if __name__ == "__main__":
    from .offline import offline

    offline()
    folder = Path(sys.argv[2]).resolve()
    import os

    os.chdir(folder)
    print(check(sys.argv[1], folder))
