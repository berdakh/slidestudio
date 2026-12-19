"""Exercise the installed desktop entry point, including its frozen worker."""

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from pptx import Presentation
from pypdfium2 import PdfDocument

from . import persistence as db
from .platform_support import worker_arguments
from .presentation import Presentation as SlideShow


def check(app, window, report):
    try:
        app.processEvents()
        with TemporaryDirectory() as workspace:
            root = Path(workspace)
            window.error = fail
            window.s["notes"] = "Speaker notes from the installed app"
            report.write_text("Saving and reopening the project.\n", encoding="utf-8")
            project = root / "project"
            project.mkdir()
            if not window.save(destination=project):
                raise RuntimeError("Could not save a project")
            notes = db.read(project / "manifest.json")["slides"][0]["notes"]
            window.new()
            window.open_path(project / "manifest.json")
            if window.s["notes"] != notes:
                raise RuntimeError("Reopening the saved project lost speaker notes")
            show = SlideShow(window, window.slides, 0, window.screen())
            show.show()
            app.processEvents()
            if show.audience.grab().isNull():
                raise RuntimeError("The slideshow rendered an empty surface")
            show.reject()
            for extension in ("pdf", "pptx"):
                report.write_text(f"Exporting {extension} using the installed worker.\n", encoding="utf-8")
                output = root / ("export." + extension)
                request = dict(
                    mode="snapshots", data=window.data, root=str(window.root),
                    path=str(output), frame=-1,
                )
                (root / "request.json").write_text(json.dumps(request), encoding="utf-8")
                program, arguments = worker_arguments(root)
                result = subprocess.run([program, *arguments], timeout=90, check=False)
                if result.returncode:
                    error = root / "error.txt"
                    detail = error.read_text(encoding="utf-8") if error.exists() else result.returncode
                    raise RuntimeError(f"{extension} export worker failed ({detail})")
                if extension == "pdf":
                    document = PdfDocument(output)
                    try:
                        if len(document) != 1:
                            raise RuntimeError("PDF page count is incorrect")
                    finally:
                        document.close()
                elif Presentation(output).slides[0].notes_slide.notes_text_frame.text != notes:
                    raise RuntimeError("PowerPoint export lost speaker notes")
        report.write_text("Saved and reopened a project, presented a slide, exported PDF and PPTX.\n", encoding="utf-8")
    except Exception as exc:
        report.write_text(str(exc) + "\n", encoding="utf-8")
        raise


def fail(error):
    raise RuntimeError(str(error))
