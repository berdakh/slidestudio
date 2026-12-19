"""Freeze SlideStudio on the native Windows or macOS build machine."""

import os
import shutil
from importlib.metadata import distributions
import subprocess
import sys
import tomllib
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication


ROOT = Path(__file__).resolve().parents[1]


def build():
    os.chdir(ROOT)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication([])
    work = ROOT / "build"
    work.mkdir(exist_ok=True)
    image = QImage(512, 512, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        QSvgRenderer(str(ROOT / "src/slidestudio/slidestudio.svg")).render(painter)
    icon = work / "slidestudio.png"
    if not image.save(str(icon)):
        raise RuntimeError("Could not render the SlideStudio installer icon")
    subprocess.run([
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--windowed", "--onedir", "--name", "SlideStudio",
        "--paths", str(ROOT / "src"),
        "--specpath", str(work),
        "--workpath", str(work / "freeze"),
        "--distpath", str(ROOT / "dist"),
        "--icon", str(icon),
        "--osx-bundle-identifier", "io.github.berdakh.slidestudio",
        "--collect-data", "slidestudio",
        "--collect-all", "pptx",  # Include the templates and the oxml directory.
        "--collect-all", "pypdfium2",
        "--collect-all", "pypdfium2_raw",
        "--collect-all", "av",
        str(ROOT / "packaging/desktop_entry.py"),
    ], check=True)
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    (work / "desktop-version.txt").write_text(version, encoding="utf-8")
    copy_notices(work / "Third-party notices")


def copy_notices(target):
    target.mkdir(exist_ok=True)
    versions = [f"Python {sys.version.split()[0]} — https://www.python.org/downloads/"]
    for package in sorted(distributions(), key=lambda item: item.name.lower()):
        versions.append(f"{package.name} {package.version}")
        for item in package.files or ():
            if not any(
                part.upper().startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE"))
                for part in item.parts
            ):
                continue
            source = package.locate_file(item)
            if source.is_file() and source.suffix not in (".py", ".pyc", ".pyo"):
                output = target / package.name / Path(*item.parts).name
                output.parent.mkdir(exist_ok=True)
                shutil.copyfile(source, output)
    (target / "Package versions.txt").write_text("\n".join(versions) + "\n", encoding="utf-8")


if __name__ == "__main__":
    build()
