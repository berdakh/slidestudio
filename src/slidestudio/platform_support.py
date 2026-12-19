"""Platform limits and entry points shared by the desktop app and its workers."""

import os
import shutil
import sys
from pathlib import Path


LINUX = sys.platform.startswith("linux")
PORTABLE_TASKS = frozenset({
    "deck", "snapshots", "math", "portable", "relink", "mixdown",
    "pauses", "enhance", "speed", "performance", "review", "diagnostics",
})
LINUX_ONLY = "This feature is currently available in the Linux edition of SlideStudio."
FFMPEG_REQUIRED = "Install FFmpeg and restart SlideStudio to use MP4 export."


def prepare_desktop():
    if sys.platform == "darwin":
        # Finder does not inherit the package manager paths from Terminal.
        os.environ["PATH"] = os.pathsep.join((
            os.getenv("PATH", os.defpath), "/opt/homebrew/bin", "/usr/local/bin",
        ))


def media_tool(name):
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle and name in ("ffmpeg", "ffprobe"):
        suffix = ".exe" if sys.platform == "win32" else ""
        executable = Path(bundle) / "media-tools" / (name + suffix)
        if executable.is_file():
            return str(executable)
    return name


def state_parent():
    if sys.platform == "win32":
        return Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData/Local"))
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support"
    return Path.home() / ".local/state"


def office_executable():
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found
    if sys.platform == "darwin":
        candidate = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
    elif sys.platform == "win32":
        candidate = Path(os.getenv("ProgramFiles", "C:/Program Files")) / "LibreOffice/program/soffice.com"
    else:
        return None
    return str(candidate) if candidate.is_file() else None


def worker_arguments(folder, python=None):
    if getattr(sys, "frozen", False) and python is None:
        return sys.executable, ["--local-worker", str(folder)]
    return python or sys.executable, ["-m", "slidestudio.ai", str(folder)]
