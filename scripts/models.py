from pathlib import Path
import hashlib, json, os, shutil, tempfile, urllib.request

root = Path(
    os.getenv("SLIDESTUDIO_MODELS", Path.home() / ".local/share/slidestudio/models")
)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


for name, (url, expected) in json.loads(
    Path(__file__).with_suffix(".json").read_text()
).items():
    path = root / name
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists():
        if digest(path) == expected:
            continue
        raise ValueError(f"Unexpected file at {path}. Move it aside before retrying.")
    print("Getting", name, flush=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        part = Path(temp) / "download"
        with urllib.request.urlopen(url, timeout=180) as src, part.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        if digest(part) != expected:
            raise ValueError("Checksum mismatch: " + name)
        os.link(part, path)
print("All model files verified in", root)
