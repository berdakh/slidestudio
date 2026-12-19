"""Bounded local diagnostics. Never log raw error strings or task arguments."""

import faulthandler
import logging
import os
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import persistence as db

LIMIT = 512 * 1024
COPIES = 2
logger = logging.getLogger("slidestudio")
_handler = None
_fault_file = None
_write_failed = False

# Only these descriptions are persisted. FFmpeg and inference output may
# contain paths, speaker notes, command lines or credentials.
REASONS = (
    (("no microphone",), "No microphone detected. Check Sound → Input."),
    (
        ("speaker monitor",),
        "Speaker monitor unavailable. Check echo cancellation settings.",
    ),
    (
        ("permission denied", "access denied", "operation not permitted"),
        "Access denied. Check permissions.",
    ),
    (
        ("no space left", "512 mib", "disk full"),
        "Low disk space. Free space before retrying.",
    ),
    (("read-only file system",), "The destination is read-only."),
    (
        ("no such file", "not found"),
        "A required file, device or application was not found.",
    ),
    (
        ("file exists", "empty directory"),
        "The destination already exists or is not empty.",
    ),
    (("not a directory",), "The selected location is not a folder."),
    (
        ("inappropriate ioctl", "invalid argument for device"),
        "Unsupported device. Select a different camera or input.",
    ),
    (
        ("device or resource busy", "device busy"),
        "Device busy. Close other applications using it.",
    ),
    (
        ("connection refused", "network is unreachable"),
        "Connection unavailable. Check the service or network.",
    ),
    (("timed out", "timeout"), "The operation timed out."),
    (("out of memory", "cannot allocate memory"), "Insufficient memory."),
    (("locked", "unlock"), "A layer is locked."),
    (
        ("invalid data", "invalid or duplicate", "unsupported project"),
        "Invalid or unsupported data.",
    ),
)


def folder():
    return db.home() / "logs"


def describe(error):
    detail = "Operation failed"
    if isinstance(error, (str, BaseException)):
        try:
            text = str(error).casefold()
        except Exception:  # noqa: BLE001 - a broken __str__ must not mask the original error
            text = ""
        for matches, description in REASONS:
            if any(m in text for m in matches):
                detail = description
                break
    if isinstance(error, BaseException):
        detail += " • " + type(error).__name__
        if isinstance(error, OSError) and isinstance(error.errno, int):
            detail += f" (errno {error.errno})"
    return detail


def failure(operation, error=None, *, code=None, caller=None):
    """operation must be a developer-defined label, never a project value."""
    parts = [operation]
    if error is not None:
        parts.append(describe(error))
    if isinstance(code, int):
        parts.append(f"Exit {code}")
    frame = caller if caller is not None else sys._getframe(1)
    parts.append(
        f"{Path(frame.f_code.co_filename).name} · {frame.f_code.co_name} · {frame.f_lineno}"
    )
    logger.error(" | ".join(parts))


def editor_error(error):
    caller = sys._getframe(2)
    name = caller.f_code.co_name
    operation = {
        "save": "Save project",
        "backup": "Save recovery copy",
        "open_path": "Open project",
        "import_paths": "Import media",
        "record": "Recording",
        "publish": "Export",
        "run": "Local task",
    }.get(name, "Editor")
    failure(operation, error, caller=caller)


class LocalHandler(RotatingFileHandler):
    def _open(self):
        return open(
            self.baseFilename,
            self.mode,
            encoding="utf-8",
            errors="replace",
            opener=lambda path, flags: os.open(path, flags | os.O_NOFOLLOW, 0o600),
        )

    def handleError(self, record):
        global _write_failed
        _write_failed = True


def available():
    return _handler is not None and not _write_failed


def _exception(operation, kind, tb):
    frames = (
        " ← ".join(
            f"{Path(f.f_code.co_filename).name}:{line} {f.f_code.co_name}"
            for f, line in traceback.walk_tb(tb)
        )
        if tb
        else ""
    )
    logger.error("%s | %s | %s", operation, kind.__name__, frames[-1600:])


def enable():
    global _handler, _fault_file
    # Keep the no-follow guarantee on the platforms that support this logger.
    if _handler is not None or not hasattr(os, "O_NOFOLLOW"):
        return
    try:
        root = folder()
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        handler = LocalHandler(
            root / "editor.log", maxBytes=LIMIT, backupCount=COPIES, encoding="utf-8"
        )
    except (OSError, ValueError):
        return
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
        )
    )
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    _handler = handler
    session = os.getenv("XDG_SESSION_TYPE", "").lower()
    if session not in ("x11", "wayland"):
        session = "unknown"
    revision = ""
    try:
        commit = Path("/usr/share/slidestudio/GIT_COMMIT").read_text().strip()
        if len(commit) == 40 and all(c in "0123456789abcdef" for c in commit):
            revision = f" • Installed package {commit[:10]}"
    except (OSError, UnicodeError):
        pass
    logger.info(
        "Started SlideStudio 2.2.0 • Python %s • %s%s",
        sys.version.split()[0],
        session,
        revision,
    )
    old = sys.excepthook
    old_thread = threading.excepthook

    def record(kind, error, tb):
        try:
            _exception("Unhandled exception", kind, tb)
        finally:
            old(kind, error, tb)

    def worker(args):
        try:
            if args.exc_type is not SystemExit:
                _exception("Background thread", args.exc_type, args.exc_traceback)
        finally:
            old_thread(args)

    sys.excepthook = record
    threading.excepthook = worker
    # faulthandler holds a file descriptor. Keep it separate from the
    # rotating log so rollover cannot redirect a crash into another file.
    try:
        crash = root / "native-crash.log"
        if crash.is_file() and crash.stat().st_size:
            crash.replace(root / "native-crash.previous.log")
            logger.error(
                "Previous session | Native crash detected. See native-crash.previous.log in the log folder."
            )
        _fault_file = open(  # noqa: SIM115 - faulthandler needs the descriptor until exit
            crash,
            "ab",
            opener=lambda path, flags: os.open(path, flags | os.O_NOFOLLOW, 0o600),
        )
        faulthandler.enable(_fault_file)
    except (OSError, ValueError):
        logger.warning("Native crash tracing unavailable")


def history():
    """Newest first. Exclude legacy free-form and native stack traces."""
    lines = []
    for i in range(COPIES + 1):
        path = folder() / ("editor.log" + (f".{i}" if i else ""))
        try:
            if path.is_symlink() or not path.is_file():
                continue
            with path.open("rb") as stream:
                stream.seek(max(0, os.fstat(stream.fileno()).st_size - LIMIT))
                rows = stream.read(LIMIT).decode("utf-8", "replace").splitlines()
        except OSError:
            continue
        for row in reversed(rows):
            fields = row.split(" | ", 2)
            if (
                len(fields) == 3
                and len(fields[0]) == 19
                and fields[1] in ("INFO", "WARNING", "ERROR")
            ):
                lines.append(row)
    return lines


class Heartbeat:
    """Record one sanitized stack per long gap, even if Python was blocked."""

    def __init__(self, now):
        import threading

        self.lock = threading.Lock()
        self.ident = threading.get_ident()
        self.last = now
        self.count = 0
        self.reported = False

    def check(self, now, responding=False):
        with self.lock:
            gap = now - self.last
            report = gap >= 10 and not self.reported
            if report:
                self.count += 1
                self.reported = True
            if responding:
                self.last = now
                self.reported = False
        if report:
            stack = []
            if not responding:
                frame = sys._current_frames().get(self.ident)
                while frame and len(stack) < 16:
                    stack.append(
                        (
                            os.path.basename(frame.f_code.co_filename),
                            frame.f_lineno,
                            frame.f_code.co_name,
                        )
                    )
                    frame = frame.f_back
            frames = " ← ".join(f"{name}:{line} {fn}" for name, line, fn in stack)
            logger.warning(
                "UI heartbeat delayed %.1fs | %s",
                gap,
                frames or "Editor responded again",
            )


def watch(app):
    from threading import Event, Thread
    from time import monotonic

    from PySide6.QtCore import QTimer

    heartbeat = app.heartbeat = Heartbeat(monotonic())
    stop = Event()
    timer = QTimer(app)
    timer.timeout.connect(lambda: heartbeat.check(monotonic(), responding=True))
    timer.start(1000)
    app.aboutToQuit.connect(stop.set)

    def monitor():
        while not stop.wait(2):
            heartbeat.check(monotonic())

    Thread(target=monitor, daemon=True, name="UI heartbeat").start()
