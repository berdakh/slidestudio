"""Install and run the optional English Chatterbox narrator."""

from .platform_support import media_tool
from .platform_support import LINUX, LINUX_ONLY
import os
import subprocess
import sys
from functools import lru_cache
from pathlib import Path


VOICE = "a_personal"
NAME = "Chatterbox"
PACKAGE = "chatterbox-tts==0.1.7"


def runtime():
    data = Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local/share"))
    return data / "slidestudio" / "chatterbox-0.1.7"


def interpreter():
    return runtime() / "bin/python"


def available():
    return LINUX and (runtime() / "ready").is_file() and interpreter().is_file()


def install():
    if not LINUX:
        raise RuntimeError(LINUX_ONLY)
    import fcntl

    root = runtime()
    root.mkdir(parents=True, exist_ok=True)
    with (root / "setup.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if available():
            return
        if not interpreter().is_file():
            subprocess.run([sys.executable, "-m", "venv", str(root)], check=True)
        pip = [str(interpreter()), "-m", "pip", "--disable-pip-version-check", "install"]
        subprocess.run(
            pip + ["--index-url", "https://download.pytorch.org/whl/cpu",
                   "torch==2.6.0", "torchaudio==2.6.0"],
            check=True,
        )
        subprocess.run(pip + [PACKAGE], check=True)
        check_model(offline=False)
        (root / "ready").touch()


def check_model(*, offline):
    env = dict(
        os.environ,
        HF_HUB_CACHE=str(runtime() / "models"),
        HF_HUB_DISABLE_TELEMETRY="1",
        HF_HUB_OFFLINE="1" if offline else "0",
    )
    subprocess.run(
        [
            str(interpreter()), "-c",
            "from chatterbox.tts import ChatterboxTTS; ChatterboxTTS.from_pretrained(device='cpu')",
        ],
        env=env,
        check=True,
    )


@lru_cache(maxsize=1)
def conditioned_model(reference):
    import torch
    from chatterbox.tts import ChatterboxTTS

    torch.set_num_threads(min(4, os.cpu_count() or 1))
    model = ChatterboxTTS.from_pretrained(device="cpu")
    model.prepare_conditionals(reference)
    return model


def audio_chunk(text, reference, speed, gain):
    model = conditioned_model(reference)
    audio = model.generate(text).detach().cpu().float().contiguous().numpy()
    result = subprocess.run(
        [
            media_tool("ffmpeg"), "-nostdin", "-v", "error", "-f", "f32le", "-ar", str(model.sr),
            "-ac", "1", "-i", "pipe:0", "-af", f"atempo={speed},volume={gain}",
            "-ar", "24000", "-f", "s16le", "pipe:1",
        ],
        input=audio.tobytes(),
        check=True,
        capture_output=True,
        timeout=60,
    )
    if not result.stdout:
        raise RuntimeError("Chatterbox returned empty audio.")
    return result.stdout


if __name__ == "__main__":
    if "--verify" in sys.argv:
        if not available():
            raise RuntimeError("Install Chatterbox first.")
        check_model(offline=True)
    else:
        install()
