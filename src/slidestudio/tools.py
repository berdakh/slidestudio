"""Workers for lecture assets. Only bundled operations are executed."""

from pathlib import Path
import subprocess, shutil, math
from .platform_support import media_tool
from .domain import layer, project, slide
from . import persistence as db


def convert(path, folder, fmt="pdf"):
    from .platform_support import office_executable

    app = office_executable()
    if not app:
        raise RuntimeError(
            "Install LibreOffice, import as editable objects, or open a PDF."
        )
    cmd = [
        app,
        "-env:UserInstallation=" + (folder / "office").resolve().as_uri(),
        "--headless",
        "--norestore",
        "--convert-to",
        fmt,
        "--outdir",
        str(folder),
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    result = folder / (path.stem + "." + fmt.split(":")[0])
    if proc.returncode or not result.is_file():
        raise ValueError("Cannot convert presentation. " + proc.stderr[-300:])
    return result


def picture(root, d, path, width, height, title):
    key = db.ingest(root, path, d, {})
    scale = min(1920 / width, 1080 / height)
    w, h = max(1, round(width * scale)), max(1, round(height * scale))
    return dict(
        layer("Image", title),
        asset=key,
        x=(1920 - w) // 2,
        y=(1080 - h) // 2,
        w=w,
        h=h,
        deck=True,
        locked=True,
    )


def deck(folder, path, editable=False):
    import pypdfium2 as pdf
    from .ppt_style import Palette, edge_color, notes_text
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    path = Path(path)
    d = project()
    d.update(title=path.stem, slides=[])
    ppt = None
    if path.suffix.lower() != ".pdf":
        if path.suffix.lower() == ".ppt":
            path = convert(path, folder, "pptx")
        ppt = Presentation(str(path))
        if not editable:
            path = convert(
                path,
                folder,
                'pdf:impress_pdf_Export:{"ExportHiddenSlides":{"type":"boolean","value":"true"}}',
            )
    doc = None if editable else pdf.PdfDocument(str(path))
    count = len(ppt.slides) if editable else len(doc)
    if ppt and len(ppt.slides) != count:
        raise ValueError(
            "Page count changed during conversion. Export a PDF to preserve slide order."
        )
    for i in range(count):
        print(f"Importing slide {i + 1} of {count}", flush=True)
        s = slide()
        s.update(title=f"Slide {i + 1}", notes="", deck=True)
        if ppt:
            page = ppt.slides[i]
            if page.shapes.title and page.shapes.title.text.strip():
                s["title"] = page.shapes.title.text.strip().splitlines()[0][:60]
            if page.has_notes_slide and page.notes_slide.notes_text_frame:
                s["notes"] = notes_text(page.notes_slide.notes_text_frame)
        if editable:
            palette = Palette(page)
            s["bg"] = palette.background()
            scale = min(1920 / ppt.slide_width, 1080 / ppt.slide_height)
            for j, shape in enumerate(page.shapes):
                from .decks import office_layers

                parts = list(office_layers(shape, ppt, scale, palette))
                s["layers"].extend(parts)
                if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    img = shape.image
                    source = folder / f"image{i}-{j}.{img.ext}"
                    source.write_bytes(img.blob)
                    obj = dict(
                        layer("Image", shape.name),
                        asset=db.ingest(folder, source, d, {}),
                    )
                elif shape.has_text_frame and shape.text.strip():
                    obj = layer("Text", shape.text.replace("\v", "\n"))
                    runs = shape.text_frame.paragraphs[0].runs
                    size = runs[0].font.size if runs else None
                    palette.text(shape, obj, parts[0]["color"] if parts else s["bg"])
                    obj["size"] = (
                        max(12, round(size * scale))
                        if size
                        else (62 if shape == page.shapes.title else 40)
                    )
                else:
                    continue
                obj.update(
                    deck=True,
                    x=round((1920 - ppt.slide_width * scale) / 2 + shape.left * scale),
                    y=round((1080 - ppt.slide_height * scale) / 2 + shape.top * scale),
                    w=max(1, round(shape.width * scale)),
                    h=max(1, round(shape.height * scale)),
                )
                s["layers"].append(obj)
        else:
            pg = doc[i]
            textpage = pg.get_textpage()
            s["source_text"] = textpage.get_text_bounded().strip()
            width, height = pg.get_size()
            boxes = []
            for j in range(min(textpage.count_rects(), 300)):
                left, bottom, right, top = textpage.get_rect(j)
                label = textpage.get_text_bounded(left, bottom, right, top).strip()
                if label:
                    boxes.append(
                        [
                            label,
                            left / width,
                            1 - (bottom + top) / (2 * height),
                            (right - left) / width,
                            (top - bottom) / height,
                        ]
                    )
            textpage.close()
            bmp = pg.render(scale=min(1920 / width, 1080 / height))
            png = folder / "page.png"
            bitmap = bmp.to_pil()
            s["bg"] = edge_color(bitmap)
            bitmap.save(png)
            s["layers"].append(picture(folder, d, png, width, height, s["title"]))
            s["layers"][-1]["regions"] = boxes
            bmp.close()
            pg.close()
        d["slides"].append(s)
    if doc:
        doc.close()
    db.write(folder / "manifest.json", d)
    return count


def process(mode, folder, **args):
    if mode == "diagram_plan":
        from .diagram_assistant import generate

        return generate(folder, **args)
    if mode == "audio_review":
        from .audio_review import analyze

        return analyze(**args)
    if mode == "ink_math":
        from .handwriting import recognize

        return recognize(folder, **args)
    if mode == "snapshots":
        from .slide_io import snapshots

        return snapshots(**args)
    if mode == "lab_match":
        from .lab import EXAMPLES
        from .ai import animate

        return animate(
            args["prompt"], {k: k + " scientific animation" for k in EXAMPLES}
        )
    if mode == "mixdown":
        from .mixer import process as mixdown

        return mixdown(folder, **args)
    if mode in ("portable", "relink"):
        from . import projects

        return getattr(projects, mode)(**args)
    if mode in ("enhance", "presenter", "pauses"):
        from . import finishing

        if mode == "pauses":
            return finishing.pauses(**args)
        return getattr(finishing, mode)(folder, **args)
    if mode == "course":
        from .course import produce_course

        return produce_course(folder, **args)
    if mode == "diagram":
        from .course import diagram

        return diagram(**args)
    if mode == "speed":
        from .editing import speed_copy

        return speed_copy(folder, **args)
    if mode == "performance":
        from .performance import report

        return report(**args)
    if mode == "audit":
        from .review import speech_review

        return speech_review(**args)
    if mode == "review":
        from .review import inspect

        return inspect(**args, deep=True)
    if mode == "diagnostics":
        from .review import diagnostics

        return diagnostics(**args)
    if mode == "deck":
        return deck(folder, **args)
    if mode == "produce":
        from .production import produce

        return produce(folder, **args)
    if mode == "draft":
        from .writer import draft

        return draft(folder, **args)
    if mode == "batch":
        from .ai import narrate

        for i, text in enumerate(args["scripts"]):
            print(f"Narrating slide {i + 1} of {len(args['scripts'])}", flush=True)
            narrate(
                text,
                args["voice"],
                folder / f"Voice-{i + 1}.wav",
                **args.get("speech", {}),
                **(args["contexts"][i] if "contexts" in args else {"index": i}),
                **({"reference": args["reference"]} if args.get("reference") else {}),
            )
        return len(args["scripts"])
    if mode == "latex":
        from .latex import render

        return render(folder, **args)
    if mode == "math":
        from matplotlib import rc_context
        from matplotlib.mathtext import math_to_image
        from matplotlib.font_manager import FontProperties

        with rc_context({"savefig.transparent": True, "savefig.facecolor": "none"}):
            math_to_image(
                "$" + args["formula"].strip("$") + "$",
                folder / "formula.png",
                prop=FontProperties(size=36),
                dpi=200,
                format="png",
            )
        return True
    if mode == "sound":
        import numpy as np

        source = args["path"]
        if args["clean"]:
            source = str(folder / "Clean.wav")
            subprocess.run(
                [
                    media_tool("ffmpeg"),
                    "-v",
                    "error",
                    "-i",
                    args["path"],
                    "-map",
                    "0:a:0",
                    "-af",
                    "highpass=f=70,afftdn=nr=12:nf=-35:tn=1",
                    "-ar",
                    "48000",
                    source,
                ],
                check=True,
            )
        with (folder / "pcm").open("wb") as f:
            subprocess.run(
                [
                    media_tool("ffmpeg"),
                    "-v",
                    "error",
                    "-i",
                    source,
                    "-map",
                    "0:a:0",
                    "-ac",
                    "1",
                    "-ar",
                    "6000",
                    "-f",
                    "s16le",
                    "-",
                ],
                stdout=f,
                check=True,
            )
        pcm = np.memmap(folder / "pcm", dtype="<i2", mode="r")
        peaks = []
        for i in range(0, len(pcm), 1200000):
            a = pcm[i : i + 1200000].astype("float32")
            peaks.extend(
                np.abs(np.pad(a, (0, -len(a) % 200)))
                .reshape(-1, 200)
                .max(axis=1)
                .astype("int32")
                .tolist()
            )
        return peaks
    if mode == "science":
        from .science import render

        return render(folder, **args)
    raise ValueError(mode)
