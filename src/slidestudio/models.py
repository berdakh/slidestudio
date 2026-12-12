"""Model catalog and verified installer, usable without a running Qt application."""

from pathlib import Path
from importlib.util import find_spec
import sys, hashlib, json, os, tempfile, urllib.request, subprocess, shutil
from .ai import root

CATALOG = json.loads(Path(__file__).with_suffix(".json").read_text())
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


def available(name):
    _, _, files, mod = GROUPS[name]
    return (
        all((root / file).is_file() for file in files)
        and find_spec(mod) is not None
        and (name == "Qwen3 VL" or find_spec("onnxruntime") is not None)
    )


def fetch(name, verify=False):
    for file in GROUPS[name][2]:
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
            if shutil.which("curl"):
                subprocess.run(
                    [
                        "curl",
                        "-fsSL",
                        "--proto",
                        "=https",
                        "--retry",
                        "2",
                        "--max-time",
                        "900",
                        "-o",
                        str(part),
                        url,
                    ],
                    check=True,
                )
            else:
                with (
                    urllib.request.urlopen(url, timeout=180) as src,
                    part.open("xb") as dst,
                ):
                    shutil.copyfileobj(src, dst)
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
                "kokoro-onnx==0.4.9",
                "faster-whisper==1.2.1",
                "onnxruntime==1.32.0",
                "tokenizers==0.23.3",
                "numpy==2.5.5",
                "ctranslate2==4.9.2",
            ],
            check=True,
        )
    fetch(name, verify)
    if not available(name):
        raise RuntimeError("AI runtime unavailable. Click Install.")


if __name__ == "__main__":
    install(sys.argv[1], "--verify" in sys.argv)
