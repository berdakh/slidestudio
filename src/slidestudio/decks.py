"""Import simple editable Office objects and apply reusable presentation styles."""

from .domain import layer, uid
from copy import deepcopy


def office_layers(shape, ppt, scale, palette):
    from pptx.oxml.ns import qn
    from pptx.enum.shapes import MSO_SHAPE_TYPE, MSO_AUTO_SHAPE_TYPE

    x = round((1920 - ppt.slide_width * scale) / 2 + shape.left * scale)
    y = round((1080 - ppt.slide_height * scale) / 2 + shape.top * scale)
    w, h = max(1, round(shape.width * scale)), max(1, round(shape.height * scale))
    common = dict(deck=True, x=x, y=y, w=w, h=h)
    if shape.shape_type == MSO_SHAPE_TYPE.LINE:
        line = shape._element.find(qn("p:spPr") + "/" + qn("a:ln"))
        if line is None:
            return
        solid = line.find(qn("a:solidFill"))
        stroke = palette.color(solid)
        if not stroke:
            return
        alpha = solid.find(".//" + qn("a:alpha"))
        opacity = round(int(alpha.get("val")) / 1000) if alpha is not None else 100
        if opacity:
            yield dict(
                layer("Ink", shape.name),
                deck=True,
                tool="Pen",
                locked=True,
                x=0,
                y=0,
                w=1920,
                h=1080,
                opacity=opacity,
                color=stroke,
                stroke=max(1, round(int(line.get("w", "12700")) * scale)),
                points=[
                    [
                        0,
                        round((1920 - ppt.slide_width * scale) / 2 + px * scale),
                        round((1080 - ppt.slide_height * scale) / 2 + py * scale),
                    ]
                    for px, py in [
                        (shape.begin_x, shape.begin_y),
                        (shape.end_x, shape.end_y),
                    ]
                ],
            )
    elif shape.has_table:
        table = shape.table
        for r, row in enumerate(table.rows):
            left = x
            height = max(1, round(row.height * scale))
            for c, col in enumerate(table.columns):
                width = max(1, round(col.width * scale))
                cell = table.cell(r, c)
                if not cell.is_spanned:
                    cw = max(
                        1,
                        round(
                            sum(
                                table.columns[i].width
                                for i in range(c, c + cell.span_width)
                            )
                            * scale
                        ),
                    )
                    ch = max(
                        1,
                        round(
                            sum(
                                table.rows[i].height
                                for i in range(r, r + cell.span_height)
                            )
                            * scale
                        ),
                    )
                    pos = dict(
                        deck=True, x=left, y=y, w=max(1, cw - 2), h=max(1, ch - 2)
                    )
                    yield dict(
                        layer("Rectangle", f"Cell {r + 1},{c + 1}"),
                        **pos,
                        color="#284592" if not r else "#e4edff",
                    )
                    text = dict(
                        layer(text=cell.text),
                        **pos,
                        color="#ffffff" if not r else "#182749",
                        size=min(38, max(12, ch // 2)),
                    )
                    text.update(x=left + 8, w=max(1, cw - 16))
                    yield text
                left += width
            y += height
    elif shape.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and shape.auto_shape_type in (
        MSO_AUTO_SHAPE_TYPE.OVAL,
        MSO_AUTO_SHAPE_TYPE.RECTANGLE,
        MSO_AUTO_SHAPE_TYPE.ROUNDED_RECTANGLE,
    ):
        props = shape._element.find(qn("p:spPr"))
        if props is None or props.find(qn("a:noFill")) is not None:
            return
        solid = props.find(qn("a:solidFill"))
        if (
            solid is not None
            and solid.find(".//" + qn("a:alpha") + "[@val='0']") is not None
        ):
            return
        ref = shape._element.find(qn("p:style") + "/" + qn("a:fillRef"))
        fill = palette.color(solid) or palette.color(ref)
        if not fill:
            return
        yield dict(
            layer(
                "Ellipse"
                if shape.auto_shape_type == MSO_AUTO_SHAPE_TYPE.OVAL
                else "Rectangle",
                shape.name,
            ),
            **common,
            color=fill,
            rotation=round(shape.rotation),
        )
    else:
        tokens = [
            n.text or ""
            for n in shape._element.iter(
                "{http://schemas.openxmlformats.org/officeDocument/2006/math}t"
            )
        ]
        if tokens and not (shape.has_text_frame and shape.text.strip()):
            yield dict(layer(text=" ".join(tokens)), **common, size=42)


def apply_master(data, source):
    """Copy selected slide's background and explicitly marked master elements."""
    items = [o for o in source["layers"] if o.get("master")]
    for s in data["slides"]:
        if s is source:
            continue
        s["bg"] = source["bg"]
        copies = [
            dict(deepcopy(o), id=uid(), length=s["frames"], start=0, offset=0, group="")
            for o in items
        ]
        s["layers"] = copies + [o for o in s["layers"] if not o.get("master")]


def layout(s, style):
    objects = [
        o
        for o in s["layers"]
        if not o["locked"]
        and not o.get("caption")
        and not o.get("master")
        and o["kind"] in ("Text", "Image", "Video")
    ]
    if not objects:
        raise ValueError("Select a slide with unlocked content.")
    title = objects.pop(0)
    title.update(x=110, y=75, w=1700, h=150)
    if title["kind"] == "Text":
        title["size"] = 68
    cols = 2 if style == "Two columns" else 1
    rows = max(1, (len(objects) + cols - 1) // cols)
    if rows > 12:
        raise ValueError("Use a simpler slide with fewer layers.")
    for i, o in enumerate(objects):
        cell = 1700 // cols
        height = 784 // rows
        o.update(
            x=110 + i % cols * cell,
            y=238 + i // cols * height,
            w=cell - 28,
            h=height - 22,
        )
        if o["kind"] == "Text":
            o["size"] = min(50, max(16, height // 3))
