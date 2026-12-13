"""Resolve editable PowerPoint colors in the scope of each slide's own master."""

from colorsys import hls_to_rgb, rgb_to_hls

from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn


def readable(background):
    r, g, b = bytes.fromhex(background[1:])
    return "#FFFFFF" if 299 * r + 587 * g + 114 * b < 135000 else "#182749"


def edge_color(image):
    # Fill the letterbox from the actual page, independently of the editor palette.
    rgb = image.convert("RGB")
    w, h = rgb.size
    pixels = [
        rgb.getpixel((x, y))
        for i in range(1, 10)
        for x, y in [
            (0, i * h // 10),
            (w - 1, i * h // 10),
            (i * w // 10, 0),
            (i * w // 10, h - 1),
        ]
    ]
    return "#{:02X}{:02X}{:02X}".format(
        *tuple(sorted(channel)[len(pixels) // 2] for channel in zip(*pixels))
    )


class Palette:
    def __init__(self, page):
        self.layout = page.slide_layout
        self.master = self.layout.slide_master
        self.chain = (page, self.layout, self.master)
        self.colors = {
            "dk1": "000000",
            "lt1": "FFFFFF",
            "dk2": "1F497D",
            "lt2": "EEECE1",
        }
        try:
            theme = self.master.part.part_related_by(RT.THEME)
        except KeyError:
            pass
        else:
            from pptx.oxml import parse_xml

            scheme = parse_xml(theme.blob).find(".//" + qn("a:clrScheme"))
            if scheme is not None:
                for entry in scheme:
                    if len(entry):
                        self.colors[entry.tag.split("}")[-1]] = entry[0].get(
                            "lastClr", entry[0].get("val", "")
                        )
        self.mapping = {"bg1": "lt1", "tx1": "dk1", "bg2": "lt2", "tx2": "dk2"}
        master_map = self.master._element.find(qn("p:clrMap"))
        if master_map is not None:
            self.mapping.update(master_map.attrib)
        for owner in (page, self.layout):
            override = owner._element.find(qn("p:clrMapOvr"))
            if override is not None and len(override):
                self.mapping.update(override[0].attrib)
                break

    def color(self, fill, default=None):
        if fill is None:
            return default
        for node in fill:
            value = node.get("val", "")
            if node.tag == qn("a:schemeClr"):
                value = self.colors.get(self.mapping.get(value, value), "")
            elif node.tag == qn("a:sysClr"):
                value = node.get("lastClr", "")
            elif node.tag != qn("a:srgbClr"):
                continue
            if len(value) != 6 or not all(c in "0123456789abcdefABCDEF" for c in value):
                return default
            rgb = [n / 255 for n in bytes.fromhex(value)]
            for child in node:
                kind = child.tag.split("}")[-1]
                if kind not in ("lumMod", "lumOff", "tint", "shade"):
                    continue
                factor = int(child.get("val", "0")) / 100000
                if kind.startswith("lum"):
                    h, l, s = rgb_to_hls(*rgb)
                    l = l * factor if kind == "lumMod" else l + factor
                    rgb = hls_to_rgb(h, min(1, max(0, l)), s)
                else:
                    rgb = [
                        v * factor + (1 - factor if kind == "tint" else 0) for v in rgb
                    ]
            return "#{:02X}{:02X}{:02X}".format(
                *tuple(max(0, min(255, round(n * 255))) for n in rgb)
            )
        return default

    def background(self):
        for owner in self.chain:
            bg = owner._element.find(qn("p:cSld") + "/" + qn("p:bg"))
            if bg is not None:
                for path in ("p:bgPr/a:solidFill", "p:bgRef"):
                    value = self.color(bg.find("/".join(map(qn, path.split("/")))))
                    if value:
                        return value
                break
        return "#" + self.colors.get(self.mapping["bg1"], "FFFFFF")

    def inherited(self, shape, paragraph):
        level = paragraph.level + 1
        props = paragraph._p.find(qn("a:pPr"))
        if props is not None:
            yield props.find(qn("a:defRPr"))
        ph = shape
        for _ in range(3):
            if ph is None:
                break
            yield ph._element.find(
                "/".join(
                    map(qn, ["p:txBody", "a:lstStyle", f"a:lvl{level}pPr", "a:defRPr"])
                )
            )
            ph = getattr(ph, "_base_placeholder", None)
        if shape.is_placeholder:
            kind = str(shape.placeholder_format.type).split()[0]
            style = "titleStyle" if kind in ("TITLE", "CENTER_TITLE") else "bodyStyle"
            yield self.master._element.find(
                "/".join(
                    map(
                        qn, ["p:txStyles", "p:" + style, f"a:lvl{level}pPr", "a:defRPr"]
                    )
                )
            )

    def text(self, shape, obj, background):
        paras = shape.text_frame.paragraphs
        obj["color"] = readable(background)
        spans = []
        offset = 0
        first = True
        for para in paras:
            inherited = next(
                (
                    c
                    for props in self.inherited(shape, para)
                    if props is not None
                    and (c := self.color(props.find(qn("a:solidFill"))))
                ),
                None,
            )
            pos = 0
            for run in para.runs:
                if not run.text:
                    continue
                start = para.text.find(run.text, pos)
                if start < 0:
                    continue
                pos = start + len(run.text)

                def index(n, offset=offset, text=para.text):
                    return offset + len(text[:n].encode("utf-16-le")) // 2

                font = run.font
                fill = run._r.find(qn("a:rPr") + "/" + qn("a:solidFill"))
                color = self.color(fill, inherited or readable(background))
                if first:
                    obj["color"] = color
                    if font.name:
                        obj["family"] = font.name
                    if font.bold is not None:
                        obj["bold"] = font.bold
                    if font.italic is not None:
                        obj["italic"] = font.italic
                    obj["align"] = {"CENTER": "Center", "RIGHT": "Right"}.get(
                        str(para.alignment).split()[0], "Left"
                    )
                    first = False
                fmt = {}
                if color != obj["color"]:
                    fmt["color"] = color
                if font.bold is not None and font.bold != obj.get("bold", True):
                    fmt["weight"] = 700 if font.bold else 400
                if font.italic is not None and font.italic != obj.get("italic", False):
                    fmt["italic"] = font.italic
                if fmt:
                    spans.append([index(start), index(pos), fmt])
            offset += len(para.text.encode("utf-16-le")) // 2 + 1
        if spans:
            obj["runs"] = spans


def notes_text(frame):
    lines = []
    for para in frame.paragraphs:
        text = para.text.replace("\v", "\n")
        props = para._p.find(qn("a:pPr"))
        if (
            props is not None
            and text.strip()
            and any(
                props.find(qn(tag)) is not None for tag in ("a:buChar", "a:buAutoNum")
            )
        ):
            text = "• " + text
        lines.append(text)
    return "\n".join(lines).strip()
