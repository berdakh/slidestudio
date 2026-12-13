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
            "2.0.0 • Python %s • %s",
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
