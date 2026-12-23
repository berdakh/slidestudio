"""Model catalog and verified installer, usable without a running Qt application."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from importlib.util import find_spec
from pathlib import Path

from . import pocket_voice
from .ai import root

CATALOG = json.loads(Path(__file__).with_suffix(".json").read_text())
AI_PACKAGES = (
    "kokoro-onnx==0.4.9",
    "faster-whisper==1.2.1",
    "onnxruntime==1.32.0",
    "tokenizers==0.23.3",
    "numpy==2.5.5",
    "ctranslate2==4.9.2",
    "pyworld-prebuilt==0.3.6.post1",
)
GROUPS = {
    "MODNet": (
        "Presenter background removal",
        "6.4 MiB",
        ["modnet.onnx"],
        "onnxruntime",
    ),
    "Qwen3 VL": (
        "Lecture scripts from slides",
        "1.6 GiB",
        [k for k in CATALOG if k.startswith("writer/")],
        "tarfile",
    ),
    "Kokoro": (
        "English and multilingual voices",
        "338 MiB",
        ["kokoro.onnx", "voices.bin"],
        "kokoro_onnx",
    ),
    "Whisper Tiny": (
        "Quick captions",
        "75 MiB",
        [k for k in CATALOG if k.startswith("whisper/")],
        "faster_whisper",
    ),
    "Whisper Small": (
        "Detailed captions",
        "464 MiB",
        [k for k in CATALOG if k.startswith("small/")],
        "faster_whisper",
    ),
    "MiniLM": (
        "Motion matching",
        "23 MiB",
        ["mini.onnx", "tokenizer.json"],
        "tokenizers",
    ),
}


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def voice_model(voice):
    """The component a narrator voice needs."""
    return pocket_voice.NAME if voice in pocket_voice.SPEAKERS else "Kokoro"


def available(name):
    if name == pocket_voice.NAME:
        return pocket_voice.available()
    _, _, files, mod = GROUPS[name]
    return (
        all((root / file).is_file() for file in files)
        and find_spec(mod) is not None
        and (name == "Qwen3 VL" or find_spec("onnxruntime") is not None)
    )


def response_size(headers):
    """Read only the last response. Redirect bodies are not the model."""
    if not headers.exists():
        return 0
    raw = headers.read_bytes()
    final = raw.rsplit(b"HTTP/", 1)[-1].splitlines()
    if not final or final[0].split()[1:2] != [b"200"]:
        return 0
    for line in final[1:]:
        key, _, value = line.partition(b":")
        if key.lower() == b"content-length" and value.strip().isdigit():
            return int(value)
    # A model host can supply the artifact size on the redirect before a chunked response.
    for line in reversed(raw.splitlines()):
        key, _, value = line.partition(b":")
        if key.lower() == b"x-linked-size" and value.strip().isdigit():
            return int(value)
    return 0


def download(url, part, update):
    if shutil.which("curl"):
        headers = part.with_name("headers")
        command = [
            "curl",
            "-fsSL",
            "--proto",
            "=https",
            "--connect-timeout",
            "30",
            "--speed-limit",
            "1",
            "--speed-time",
            "90",
            "--retry",
            "2",
            "--dump-header",
            str(headers),
            "-o",
            str(part),
            url,
        ]
        with subprocess.Popen(command) as proc:
            try:
                while proc.poll() is None:
                    update(
                        part.stat().st_size if part.exists() else 0,
                        response_size(headers),
                    )
                    try:
                        proc.wait(timeout=0.4)
                    except subprocess.TimeoutExpired:
                        pass
                if proc.returncode:
                    raise RuntimeError(
                        f"Download failed (curl {proc.returncode}). Check your connection and retry."
                    )
                update(part.stat().st_size, response_size(headers))
            finally:
                if proc.poll() is None:
                    proc.kill()
        return
    with urllib.request.urlopen(url, timeout=60) as src, part.open("xb") as dst:
        total = int(src.headers.get("Content-Length") or 0)
        while chunk := src.read1(256 * 1024):
            dst.write(chunk)
            update(dst.tell(), total)
        if total and dst.tell() != total:
            raise RuntimeError("Incomplete download. Check your connection and retry.")


def fetch(name, verify=False, *, stop=None, progress=None):
    files = GROUPS[name][2]

    def check_stop():
        if stop and stop.exists():
            raise InterruptedError

    def notify(stage, done=0, total=0):
        check_stop()
        if progress:
            progress(stage, file, index, len(files), done, total)

    def update(done, total):
        nonlocal last
        check_stop()
        now = time.monotonic()
        if now - last >= 0.3 or (total and done == total):
            notify("Downloading", done, total)
            last = now

    for index, file in enumerate(files, 1):
        last = 0
        notify("Checking")
        url, expected = CATALOG[file]
        path = root / file
        print("Checking", file, flush=True)
        if path.exists():
            if digest(path) != expected:
                raise ValueError(
                    f"Unexpected contents in {path}. Move the file aside before installing."
                )
            continue
        if verify:
            raise FileNotFoundError(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as temp:
            part = Path(temp) / "download"
            print("Downloading", file, flush=True)
            notify("Downloading")
            download(url, part, update)
            notify("Verifying")
            if digest(part) != expected:
                raise ValueError("Checksum mismatch for " + file)
            os.link(part, path)
    print(name, "verified", flush=True)


def install(name, verify=False):
    if (
        name != "Qwen3 VL"
        and not verify
        and (find_spec(GROUPS[name][3]) is None or find_spec("onnxruntime") is None)
    ):
        if sys.prefix == sys.base_prefix:
            raise RuntimeError(
                "Use the SlideStudio virtual environment to install AI packages."
            )
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                *AI_PACKAGES,
            ],
            check=True,
        )
    fetch(name, verify)
    if not available(name):
        raise RuntimeError("AI runtime unavailable. Click Install.")


if __name__ == "__main__":
    install(sys.argv[1], "--verify" in sys.argv)
