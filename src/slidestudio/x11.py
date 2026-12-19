"""X11 launch and capture checks. Never infer X11 from XWayland alone."""

import os
from .platform_support import media_tool
import subprocess


def native():
    return bool(
        os.getenv("DISPLAY")
        and not os.getenv("WAYLAND_DISPLAY")
        and os.getenv("XDG_SESSION_TYPE", "").lower() != "wayland"
    )


def configure(args):
    if "--x11" in args:
        if not native():
            raise SystemExit(
                "Start an X11 session before using --x11. For Wayland, launch normally."
            )
        os.environ["QT_QPA_PLATFORM"] = "xcb"
    elif native() and os.getenv("XDG_SESSION_TYPE") == "x11":
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")


def ordered_screens(window):
    from PySide6.QtGui import QGuiApplication

    screen = window.screen()
    return [screen] + [other for other in QGuiApplication.screens() if other != screen]


def sources(window):
    from .capture import devices

    screen = window.screen()
    size = screen.size() * screen.devicePixelRatio()
    options = devices(f"{size.width()}x{size.height()}")
    if native() and options["Screen"]:
        screens = ordered_screens(window)
        if len(screens) > 1:
            args = next(iter(options["Screen"].values()))
            choices = {}
            for i, s in enumerate(screens, 1):
                geo = s.geometry()
                if geo.x() < 0 or geo.y() < 0:
                    continue
                pixels = s.size() * s.devicePixelRatio()
                cmd = list(args)
                cmd[cmd.index("-video_size") + 1] = (
                    f"{pixels.width()}x{pixels.height()}"
                )
                cmd[-1] += f"+{geo.x()},{geo.y()}"
                choices[
                    f"X11 • {s.name()} • {pixels.width()} × {pixels.height()} ({i})"
                ] = cmd
            options["Screen"] = choices
    return options


def probe(args):
    subprocess.run(
        [
            media_tool("ffmpeg"),
            "-nostdin",
            "-v",
            "error",
            *args,
            "-frames:v",
            "1",
            "-f",
            "null",
            "-",
        ],
        check=True,
        capture_output=True,
        timeout=10,
    )


def check(w):
    from PySide6.QtWidgets import QMessageBox

    if not native():
        return w.error("No native X11 session. On Wayland choose Test Wayland.")
    if (
        QMessageBox.question(
            w,
            "Test X11",
            "Read one frame of the current display with FFmpeg? The frame is discarded immediately.",
        )
        != QMessageBox.Yes
    ):
        return
    try:
        choices = sources(w)["Screen"]
        if not choices:
            return w.error(
                "No X11 screen found. Check DISPLAY and FFmpeg x11grab support."
            )
        name, args = next(iter(choices.items()))
        probe(args)
        QMessageBox.information(
            w,
            "Test X11",
            f"{name} passed. One frame captured and discarded. Audio and camera were not tested.",
        )
    except subprocess.CalledProcessError as exc:
        w.error(exc.stderr.decode(errors="replace")[-500:] or "Screen capture failed.")
    except (OSError, subprocess.TimeoutExpired) as exc:
        w.error(str(exc))
