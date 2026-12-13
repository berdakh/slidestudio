"""Small local crash log. Do not collect project contents or model prompts."""

import logging, os, sys, traceback, faulthandler
from logging.handlers import RotatingFileHandler
from . import persistence as db


def enable():
    try:
        root = db.home() / "logs"
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            root / "editor.log", maxBytes=524288, backupCount=2
        )
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        log = logging.getLogger("slidestudio")
        log.addHandler(handler)
        log.setLevel(logging.INFO)
        log.info(
            "2.1.0 • Python %s • %s",
            sys.version.split()[0],
            os.getenv("XDG_SESSION_TYPE", "unknown"),
        )
        old = sys.excepthook

        def record(kind, error, tb):
            log.error(
                "%s %s",
                kind.__name__,
                [
                    (os.path.basename(f.filename), f.lineno, f.name)
                    for f in traceback.extract_tb(tb)
                ],
            )
            old(kind, error, tb)

        sys.excepthook = record
        faulthandler.enable(handler.stream)
    except (OSError, ValueError):
        pass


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
            logging.getLogger("slidestudio").warning(
                "UI heartbeat delayed %.1fs %s", gap, stack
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
