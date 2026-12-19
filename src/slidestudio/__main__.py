def main():
    import sys, os
    from .platform_support import prepare_desktop

    prepare_desktop()
    if len(sys.argv) == 3 and sys.argv[1] == "--local-worker":
        from pathlib import Path
        from .ai import worker

        folder = Path(sys.argv[2])
        try:
            worker(folder)
        except Exception as exc:
            (folder / "error.txt").write_text(str(exc), encoding="utf-8")
            raise SystemExit(1) from exc
        return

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
    from .welcome import prefs

    identity = "slidestudio-professional"
    app = QApplication([identity])
    watch(app)
    app.setApplicationName(identity)
    app.setApplicationDisplayName("SlideStudio Professional")
    app.setDesktopFileName(identity)
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("slidestudio.svg"))))
    first_launch = not Path(prefs().fileName()).exists()
    win = Studio()
    win.show()
    if len(sys.argv) == 3 and sys.argv[1] == "--package-check":
        from .package_check import check

        check(app, win, Path(sys.argv[2]))
        win.close()
        return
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
        print("SlideStudio Professional 2.2.0 ready")
        win.close()
        return
    from .professional import recover

    recover(win, True)
    if not win.dirty:
        from .welcome import show_start
        from .tutorial import open_tour
        from PySide6.QtCore import QTimer

        def startup():
            if first_launch:
                open_tour(win)
            show_start(win)

        QTimer.singleShot(0, startup)
    app.exec()


if __name__ == "__main__":
    main()
