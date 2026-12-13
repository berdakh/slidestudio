"""Portable project copies and exact-content media rescue."""

from pathlib import Path
from zipfile import ZipFile, ZIP_STORED
import hashlib, json, shutil, tempfile, os
from . import persistence as db


def diff(old, new):
    a = {s["id"]: s for s in old["slides"]}
    b = {s["id"]: s for s in new["slides"]}
    rows = []
    if list(a) != list(b):
        rows.append("Slide order or membership changed")
    for key in dict.fromkeys([*a, *b]):
        if key not in a:
            rows.append("+ " + b[key]["title"])
        elif key not in b:
            rows.append("− " + a[key]["title"])
        elif a[key] != b[key]:
            fields = [
                k
                for k in sorted(a[key].keys() | b[key].keys())
                if a[key].get(k) != b[key].get(k)
            ]
            rows.append(b[key]["title"] + "   •   " + ", ".join(fields))
    return rows


def referenced(data):
    db.validate(data)
    keys = {o["asset"] for s in data["slides"] for o in s["layers"] if o["asset"]}
    return {k: data["assets"][k] for k in sorted(keys)}


def portable(data, root, out):
    root = Path(root)
    out = Path(out)
    if out.exists():
        raise FileExistsError("Use a new filename.")
    db.check_assets(root, data)
    data = dict(data, assets=referenced(data))
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        path = Path(tmp) / "project.zip"
        with ZipFile(path, "w", ZIP_STORED) as z:
            z.writestr("manifest.json", json.dumps(data))
            for p in sorted({a["path"] for a in data["assets"].values()}):
                z.write(root / p, p)
        with ZipFile(path) as z:
            if z.testzip():
                raise ValueError("Archive verification failed")
        os.link(path, out)
    return str(out)


def relink(data, root, search):
    root = Path(root)
    db.prepare(root)
    missing = {}
    for a in referenced(data).values():
        p = root / a["path"]
        if p.is_symlink():
            raise ValueError("Refusing a symbolic link")
        if not p.exists():
            missing.setdefault(a["sha256"], set()).add(p)
    count = 0
    for p in Path(search).rglob("*"):
        if not missing:
            break
        if p.is_symlink() or not p.is_file():
            continue
        with p.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        if digest not in missing:
            continue
        for dst in missing.pop(digest):
            with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
                copy = Path(tmp) / "verified"
                shutil.copyfile(p, copy)
                with copy.open("rb") as f:
                    if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                        raise ValueError("Source changed during rescue")
                os.link(copy, dst)
                count += 1
    return [count, sum(map(len, missing.values()))]
