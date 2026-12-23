"""Install and run the optional Alba narrator: Kyutai's Pocket TTS, an English voice model that needs no GPU.

PyTorch stays out of SlideStudio's own environment. Narration starts one helper process in Pocket TTS's environment,
sends it a phrase at a time, and gets 24 kHz samples back. The helper ends with the narration.
"""

import hashlib
import json
import os
import struct
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from .platform_support import LINUX, LINUX_ONLY, media_tool

VOICE = "ap_alba"
SPEAKER = "alba"
NAME = "Alba (Pocket TTS)"
LABEL = "Alba (English, most natural) • " + VOICE
# Pocket TTS names the exact revision of the model it downloads, but accepts any newer library. tokenizers 1.0 breaks it.
PACKAGES = (
    "pocket-tts==4.0.1", "tokenizers==0.23.3", "huggingface-hub==2.8.0", "safetensors==0.8.0", "numpy==2.5.5",
    "scipy==1.18.1", "sentencepiece==0.2.3", "einops==0.8.2", "pydantic==2.14.4",
)
TORCH = "torch==2.15.0"
CREDIT = "Alba: Pocket TTS by Kyutai, voice by Alba MacKenna. Both CC BY 4.0: credit them when you publish."


def runtime():
    data = Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local/share"))
    return data / "slidestudio" / "pocket-tts-4.0.1"


def interpreter():
    return runtime() / "bin/python"


def available():
    return LINUX and (runtime() / "ready").is_file() and interpreter().is_file()


def environment(*, offline=True):
    return dict(
        os.environ,
        PYTHONPATH=str(Path(__file__).resolve().parent.parent),
        HF_HUB_CACHE=str(runtime() / "models"),
        HF_HUB_DISABLE_TELEMETRY="1",
        HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
        HF_HUB_OFFLINE="1" if offline else "0",
    )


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
            pip + ["--index-url", "https://download.pytorch.org/whl/cpu", TORCH], check=True
        )
        subprocess.run(pip + [*PACKAGES], check=True)
        check_model(offline=False)
        check_model(offline=True)
        (root / "ready").touch()
        print(CREDIT, flush=True)


def check_model(*, offline):
    """Load the model and voice and read a sentence, which also downloads them the first time."""
    subprocess.run(
        [str(interpreter()), "-m", "slidestudio.pocket_voice", "--check"],
        env=environment(offline=offline),
        check=True,
    )


@lru_cache(maxsize=1)
def model():
    import torch
    from pocket_tts import TTSModel

    torch.set_num_threads(min(2, os.cpu_count() or 1))
    speech = TTSModel.load_model()
    return speech, speech.get_state_for_audio_prompt(SPEAKER)


def speak(text):
    """16-bit samples for a phrase. The same words always get the same reading, so a retake keeps the timing."""
    import torch

    speech, state = model()
    if speech.sample_rate != 24000:
        raise ValueError("Unexpected Pocket TTS sample rate")
    torch.manual_seed(int(hashlib.sha1(text.encode()).hexdigest()[:8], 16))
    audio = speech.generate_audio(state, text).detach().cpu().float().numpy().ravel()
    if not len(audio):
        raise RuntimeError("Pocket TTS returned empty audio.")
    return (audio.clip(-1, 1) * 32767).astype("<i2").tobytes()


def serve():
    """Helper process: a JSON line with the text in; a status byte, a length and the samples (or an error) out."""
    reply = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)  # anything a library prints must not end up in the samples
    for line in sys.stdin:
        try:
            status, body = b"+", speak(json.loads(line))
        except Exception as exc:
            status, body = b"!", f"{type(exc).__name__}: {exc}".encode()
        reply.write(status + struct.pack("<I", len(body)) + body)
        reply.flush()


@lru_cache(maxsize=1)
def helper():
    if not available():
        raise RuntimeError(f"Install {NAME} in Settings → Models, or choose another voice.")
    return subprocess.Popen(
        [str(interpreter()), "-m", "slidestudio.pocket_voice", "--serve"],
        env=environment(),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )


def ask(text):
    process = helper()
    try:
        process.stdin.write(json.dumps(text).encode() + b"\n")
        process.stdin.flush()
        head = process.stdout.read(5)
    except BrokenPipeError:
        head = b""
    if len(head) < 5:
        helper.cache_clear()
        raise RuntimeError(f"{NAME} stopped unexpectedly. Choose Verify in Settings → Models.")
    body = process.stdout.read(struct.unpack("<I", head[1:])[0])
    if head[:1] != b"+":
        raise RuntimeError(f"{NAME} could not read this text. " + body.decode(errors="replace"))
    return body


def audio_chunk(text, speed=1, gain=1):
    samples = ask(text)
    if speed == 1 and gain == 1:
        return samples
    return subprocess.run(
        [
            media_tool("ffmpeg"), "-nostdin", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1",
            "-i", "pipe:0", "-af", f"atempo={speed},volume={gain}", "-f", "s16le", "pipe:1",
        ],
        input=samples,
        check=True,
        capture_output=True,
        timeout=60,
    ).stdout


if __name__ == "__main__":
    if "--serve" in sys.argv:
        serve()
    elif "--check" in sys.argv:
        if len(speak("Welcome to this short lecture.")) < 24000:
            raise RuntimeError("Speech was too short")
    elif "--verify" in sys.argv:
        if not available():
            raise RuntimeError(f"Install {NAME} first.")
        check_model(offline=True)
        print(CREDIT)
    else:
        install()
