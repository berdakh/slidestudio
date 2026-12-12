from .studio import Studio, QApplication


def main():
    import sys, os
    from .diagnostic_log import enable

    enable()

    if "--desktop-check" in sys.argv and not (
        os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")
    ):
        raise SystemExit(
            "No active Wayland or X11 session. Run from a Linux desktop terminal."
        )
    app = QApplication([])
    win = Studio()
    win.show()
    if "--desktop-check" in sys.argv or "--render-check" in sys.argv:
        from .performance import desktop_check

        desktop_check(app, win, "--desktop-check" in sys.argv)
        return

    if "--smoke-test" in sys.argv:
        from .models import CATALOG

        app.processEvents()
        assert len(CATALOG) == 16 and win.ribbon.count() == 8
        print("SlideStudio Professional 1.6.0 ready")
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
