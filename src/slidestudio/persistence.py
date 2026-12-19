import json, shutil, os, tempfile, hashlib
from pathlib import Path
from .domain import layer, slide, uid


def validate(d):
    if d["schema_version"] != 1 or not d["slides"]:
        raise ValueError("Unsupported project")
    ids = set()
    for s in d["slides"]:
        for obj, base in [(s, slide()), *((o, layer()) for o in s["layers"])]:
            if (
                any(type(obj[k]) != type(v) for k, v in base.items())
                or obj["id"] in ids
            ):
                raise ValueError("Invalid or duplicate layer/slide")
            ids.add(obj["id"])
        if not 1 <= s["frames"] <= 10800000:
            raise ValueError("Invalid duration")
        for o in s["layers"]:
            if (
                min(o["start"], o["offset"]) < 0
                or min(o["w"], o["h"], o["length"], o["size"]) < 1
            ):
                raise ValueError("Invalid geometry or time")
            if o["asset"] and o["asset"] not in d["assets"]:
                raise ValueError("Unknown media")
    for entry in d["assets"].values():
        p = Path(entry["path"])
        if p.parent != Path("assets") or p.name in (".", ".."):
            raise ValueError("Unsafe media path")
    return d


def checksum(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def read(path):
    data = json.loads(path.read_text())
    if isinstance(data, dict) and "_checkpoint_sha256" in data:
        expected = data.pop("_checkpoint_sha256")
        if expected != checksum(data):
            raise ValueError("Damaged recovery snapshot")
    return validate(data)


def protected(path, data):
    write(path, dict(data, _checkpoint_sha256=checksum(data)))


def atomic_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", dir=path.parent, delete=False, encoding="utf-8"
        ) as f:
            temp = Path(f.name)
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
        if os.name != "nt":
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def write(path, d):
    atomic_text(path, json.dumps(validate(d), indent=2))


def prepare(root):
    for name in ("assets", "recordings", "recovery", "proxies", "thumbnails"):
        p = root / name
        if p.is_symlink():
            raise ValueError("Unsafe project folder")
        p.mkdir(parents=True, exist_ok=True)


def ingest(root, path, d, meta):
    prepare(root)
    key = uid()
    name = "assets/" + key + path.suffix.lower()
    destination = root / name
    with path.open("rb") as src:
        dst = destination.open("xb")
        try:
            with dst:
                shutil.copyfileobj(src, dst)
            with destination.open("rb") as f:
                checksum = hashlib.file_digest(f, "sha256").hexdigest()
        except OSError:
            destination.unlink(missing_ok=True)
            raise
    d["assets"][key] = dict(path=name, name=path.name, sha256=checksum, **meta)
    return key


def check_assets(root, d):
    validate(d)
    seen = set()
    for s in d["slides"]:
        for o in s["layers"]:
            key = o["asset"]
            if not key or key in seen:
                continue
            seen.add(key)
            entry = d["assets"][key]
            path = root / entry["path"]
            if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
                raise ValueError("Missing or unsafe asset: " + entry["name"])
            with path.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != entry["sha256"]:
                    raise ValueError("Media changed since import: " + entry["name"])
    return len(seen)


def home():
    from .platform_support import state_parent

    return Path(os.getenv("XDG_STATE_HOME", state_parent())) / "slidestudio"


def draft():
    folder = home() / "drafts"
    folder.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(dir=folder, prefix="Lecture-"))


def marker(root):
    key = hashlib.sha256(str(root.resolve()).encode()).hexdigest()
    return home() / "pending" / key


def checkpoint(root, d):
    prepare(root)
    latest = root / "recovery/latest.json"
    validate(d)
    try:
        old = read(latest)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        old = None
    if old != d:
        if old is not None:
            protected(root / "recovery/previous.json", old)
        protected(latest, d)
    elif not marker(root).exists():
        protected(latest, d)
    atomic_text(marker(root), str(root.resolve()))


def recoverable(root):
    for name in ["latest.json", "previous.json"]:
        path = root / "recovery" / name
        if path.is_symlink() or path.parent.is_symlink():
            continue
        try:
            return path, read(path)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    raise ValueError("Both autosaves are unavailable. Try a saved project version.")


def dismiss(root):
    marker(root).unlink(missing_ok=True)


def pending():
    result = []
    for m in (home() / "pending").glob("*"):
        try:
            root = Path(m.read_text())
            if m != marker(root):
                continue
            path, _ = recoverable(root)
            target = root / "manifest.json"
            stamp = path.stat().st_mtime_ns
            if not target.exists() or stamp > target.stat().st_mtime_ns:
                result.append((stamp, root))
        except (OSError, ValueError):
            continue
    return [r for _, r in sorted(result, reverse=True)]


def versions(root):
    return sorted((root / "recovery").glob("version-*.json"), reverse=True)


def automatic_version(root, data):
    from datetime import datetime

    recovery = root / "recovery"
    previous = max(recovery.glob("version-*-auto.json"), default=None)
    if previous is not None:
        try:
            if read(previous) == data:
                return
        except (OSError, ValueError, KeyError, TypeError):
            pass
    stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S.%f")
    protected(recovery / f"version-{stamp}-auto.json", data)


def commit(root, data):
    from datetime import datetime

    prepare(root)
    path = root / "manifest.json"
    if path.exists():
        stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S.%f")
        backup = root / "recovery" / ("version-" + stamp + ".json")
        with path.open("rb") as src, backup.open("xb") as dst:
            shutil.copyfileobj(src, dst)
    write(path, data)
    dismiss(root)
