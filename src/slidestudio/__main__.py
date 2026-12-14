def main():
    import sys, os
    from .diagnostic_log import enable, watch

    enable()
    from .x11 import configure
    configure(sys.argv)
    from .studio import Studio, QApplication

    if "--desktop-check" in sys.argv and not (
        os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")
    ):
        raise SystemExit(
            "No active Wayland or X11 session. Run from a Linux desktop terminal."
        )
    from pathlib import Path
    from PySide6.QtGui import QIcon

    identity = "slidestudio-professional"
    app = QApplication([identity])
    watch(app)
    app.setApplicationName(identity)
    app.setApplicationDisplayName("SlideStudio Professional")
    app.setDesktopFileName(identity)
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("slidestudio.svg"))))
    win = Studio()
    win.show()
    if "--desktop-check" in sys.argv or "--render-check" in sys.argv:
        from .performance import desktop_check

        desktop_check(app, win, "--desktop-check" in sys.argv)
        return

    if "--smoke-test" in sys.argv:
        from .models import CATALOG

        app.processEvents()
        assert app.desktopFileName() == "slidestudio-professional"
        assert not app.windowIcon().pixmap(64, 64).isNull()
        assert len(CATALOG) == 16 and win.ribbon.count() >= 12
        print("SlideStudio Professional 2.1.0 ready")
        win.close()
        return
    from .professional import recover

    recover(win, True)
    if not win.dirty:
        from .welcome import show_start
        from PySide6.QtCore import QTimer

        QTimer.singleShot(0, lambda: show_start(win))
    app.exec()


if __name__ == "__main__":
    main()
