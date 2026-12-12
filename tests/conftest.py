"""Keep example tests runnable in a media-free Git checkout."""

import hashlib
from pathlib import Path
import wave
import pytest
from PySide6.QtGui import QImage
from slidestudio import persistence as db


@pytest.fixture
def example_root(tmp_path):
    def resolve(name):
        src = Path(name).resolve()
        data = db.read(src / "manifest.json")
        if (src / "assets").exists():
            return src  # Check real examples without changing any hashes.
        root = tmp_path / name
        db.prepare(root)
        for asset in data["assets"].values():
            path = root / asset["path"]
            if path.suffix == ".wav":
                with wave.open(str(path), "wb") as output:
                    output.setparams((1, 2, 24000, 0, "NONE", "NONE"))
                    output.writeframes(bytes(asset["frames"] * 1600))
            else:
                image = QImage(320, 180, QImage.Format_RGB32)
                image.fill(0xFF112244)
                assert image.save(str(path))
            asset["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        db.write(root / "manifest.json", data)
        for filename in ("lecture.srt", "chapters.txt"):
            if (src / filename).is_file():
                (root / filename).write_bytes((src / filename).read_bytes())
        return root

    return resolve
