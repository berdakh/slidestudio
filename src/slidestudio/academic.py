"""Portable semester files, reviewable question drafts and separate LMS exports."""

from datetime import date, timedelta
from pathlib import Path
from html import escape
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED
import json, re, shutil, tempfile
from . import persistence as db, publishing
from .domain import uid, layer, slide, project

THEMES = {
    "Ocean": ("#102442", "#ffffff", "#49e3cc"),
    "Paper": ("#f7f9ff", "#152746", "#365bd3"),
    "Plum": ("#261e42", "#ffffff", "#ffba84"),
}
LAYOUTS = {
    "Lecture": [
        "Learning objectives",
        "Core concept",
        "Worked example",
        "Key takeaways",
    ],
    "Laboratory": ["Aim", "Equipment", "Procedure", "Observations", "Analysis"],
    "Seminar": ["Research question", "Evidence", "Discussion", "Next steps"],
}


def new():
    return dict(
        format="SlideStudio-1",
        name="New course",
        term="Semester 1",
        start=date.today().isoformat(),
        weeks=15,
        theme="Ocean",
        layout="Lecture",
        items=[],
        questions=[],
    )


def validate(d):
    if (
        d["format"] != "SlideStudio-1"
        or not 1 <= d["weeks"] <= 52
        or not d["name"].strip()
    ):
        raise ValueError("Check course name and semester length.")
    date.fromisoformat(d["start"])
    THEMES[d["theme"]]
    LAYOUTS[d["layout"]]
    ids = set()
    for item in d["items"]:
        if (
            not 1 <= item["week"] <= d["weeks"]
            or not re.fullmatch("[a-f0-9]{32}", item["id"])
            or item["id"] in ids
            or not item["title"].strip()
        ):
            raise ValueError("Check lesson titles, IDs and week numbers.")
        ids.add(item["id"])
    for q in d["questions"]:
        if (
            q["lesson"] not in ids
            or not isinstance(q["prompt"], str)
            or not isinstance(q["answer"], str)
            or type(q["approved"]) != bool
        ):
            raise ValueError("Invalid question.")
    return d


def save(root, d):
    db.atomic_text(
        root / "course.json", json.dumps(validate(d), ensure_ascii=False, indent=2)
    )


def read(root):
    return validate(json.loads((root / "course.json").read_text()))


def starts(d, week):
    return (date.fromisoformat(d["start"]) + timedelta(weeks=week - 1)).isoformat()


def ordered(d):
    return sorted(d["items"], key=lambda item: item["week"])


def folder(root, item):
    path = root / "lessons" / item["id"]
    if (
        not re.fullmatch("[a-f0-9]{32}", item["id"])
        or path.parent.is_symlink()
        or path.is_symlink()
    ):
        raise ValueError("Invalid lesson path")
    return path


def lesson(d, title):
    data = project()
    data.update(title=title, slides=[])
    bg, fg, accent = THEMES[d["theme"]]
    for i, text in enumerate([title] + LAYOUTS[d["layout"]], 1):
        s = slide()
        s.update(
            title=text,
            bg=bg,
            layers=[
                dict(
                    layer(text=f"{d['name'].upper()}   /   {i:02}"),
                    color=accent,
                    y=95,
                    h=84,
                    size=38,
                ),
                dict(layer("Rectangle", "Accent"), color=accent, y=210, h=10, w=150),
                dict(layer(text=text), color=fg, y=310, size=88, h=228, w=1650),
                dict(
                    layer(text=d["term"] if i == 1 else "Add the main point here"),
                    color=fg,
                    y=610,
                    h=190,
                    size=52,
                ),
            ],
        )
        data["slides"].append(s)
    return data


def add(root, d, week, title, source=None):
    item = dict(id=uid(), title=title.strip(), week=week)
    validate(dict(d, items=d["items"] + [item]))
    dest = folder(root, item)
    dest.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "lesson"
        db.prepare(stage)
        if source:
            data = db.read(source / "manifest.json")
            db.check_assets(source, data)
            from .course import copy_assets

            copy_assets(data, source, stage)
            if (source / "lecture.mp4").is_file() and not (
                source / "lecture.mp4"
            ).is_symlink():
                shutil.copyfile(source / "lecture.mp4", stage / "lecture.mp4")
        else:
            data = lesson(d, title)
        db.write(stage / "manifest.json", data)
        stage.rename(dest)
    d["items"].append(item)
    return item


def questions(root, item, limit=6):
    data = db.read(folder(root, item) / "manifest.json")
    result = []
    seen = set()
    for i, s in enumerate(data["slides"], 1):
        text = (
            s.get("notes", "").strip()
            or s.get("source_text", "").strip()
            or " ".join(
                o["text"]
                for o in s["layers"]
                if o["kind"] == "Text" and not o.get("caption")
            )
        )
        text = re.sub(r"\[(?:pause [^\]]+|think|ask)\]", "", text)
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
            sentence = " ".join(sentence.split())
            if not 18 <= len(sentence) <= 260 or "Add the main point" in sentence:
                continue
            terms = re.findall(
                r"(?<!\w)(?:\d+(?:\.\d+)?|[A-Z]{2,}|[A-Za-zÀ-ÿ]{6,})(?!\w)", sentence
            )
            if not terms:
                continue
            answer = max(terms, key=lambda t: (t[0].isdigit(), t.isupper(), len(t)))
            prompt = re.sub(
                r"(?<!\w)" + re.escape(answer) + r"(?!\w)", "____", sentence, flags=re.I
            )
            if prompt in seen:
                continue
            seen.add(prompt)
            result.append(
                dict(
                    lesson=item["id"],
                    slide=i,
                    prompt=prompt,
                    answer=answer,
                    approved=False,
                )
            )
            break
        if len(result) >= limit:
            break
    return result


def quiz(d):
    tree = ET.Element("quiz")
    titles = {v["id"]: v["title"] for v in d["items"]}
    for n, q in enumerate(d["questions"], 1):
        if not q["approved"]:
            continue
        if not q["answer"].strip() or not q["prompt"].strip() or "*" in q["answer"]:
            raise ValueError("Review blank fields and wildcard answers before export.")
        node = ET.SubElement(tree, "question", type="shortanswer")
        ET.SubElement(
            ET.SubElement(node, "name"), "text"
        ).text = f"{titles[q['lesson']]} • {n}"
        ET.SubElement(
            ET.SubElement(node, "questiontext", format="plain_text"), "text"
        ).text = q["prompt"]
        ET.SubElement(node, "defaultgrade").text = "1"
        ET.SubElement(node, "usecase").text = "0"
        ET.SubElement(
            ET.SubElement(node, "answer", fraction="100", format="plain_text"), "text"
        ).text = q["answer"].strip()
    if not len(tree):
        raise ValueError("Approve at least one question first.")
    ET.indent(tree)
    return ET.tostring(tree, encoding="utf-8", xml_declaration=True)


SCRIPT = """
function findAPI(win){
 for(let i=0;i<12 && win;i++){
 try{if(win.API)return win.API;if(win.parent===win)break;win=win.parent}catch(e){break}
 }return null
}
const api=findAPI(window)||findAPI(window.opener);
let active=false;
const done=document.getElementById('done'),statusLine=document.getElementById('status');
function complete(){done.disabled=true;statusLine.textContent='Completed'}
try{
 active=!!api && api.LMSInitialize('')==='true';
 if(active){
 const s=api.LMSGetValue('cmi.core.lesson_status');
 if(['completed','passed'].includes(s))complete();
 else if(!s||s==='not attempted'){api.LMSSetValue('cmi.core.lesson_status','incomplete');api.LMSCommit('')}
 }else statusLine.textContent='Preview · progress is not saved';
}catch(e){statusLine.textContent='Could not connect to LMS'}
done.onclick=()=>{
 if(!active){statusLine.textContent='Preview · progress is not saved';return}
 if(api.LMSSetValue('cmi.core.lesson_status','completed')==='true' && api.LMSCommit('')==='true')complete();
 else statusLine.textContent='Could not save. Try again.';
};
window.addEventListener('pagehide',()=>{if(active){api.LMSFinish('');active=false}});
"""


def page(d, item, captions):
    bg, fg, accent = THEMES[d["theme"]]
    track = (
        '<track default kind="captions" label="Lecture captions" src="lecture.vtt">'
        if captions
        else ""
    )
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(item["title"])}</title>
<style>body{{margin:auto;max-width:980px;padding:3vw;font:17px system-ui;background:{bg};color:{fg}}}header{{font-weight:650;color:{accent}}}video{{display:block;width:100%;max-height:62vh;margin:20px 0}}button{{background:{accent};color:{bg};font:bold 16px system-ui;border:0;padding:12px 20px;border-radius:9px}}button:disabled{{opacity:.5}}span{{padding:12px}}</style>
<header>{escape(d["name"])} &nbsp; / &nbsp; {escape(d["term"])} &nbsp; / &nbsp; Week {item["week"]}</header>
<h1>{escape(item["title"])}</h1><video controls preload="metadata" src="lecture.mp4">{track}</video>
<button id="done">Mark complete</button><span id="status" role="status"></span><script src="../progress.js"></script></html>"""


def package(root, d, out):
    validate(d)
    if not d["items"]:
        raise ValueError("Add lectures first.")
    m = ET.Element(
        "manifest",
        identifier="COURSE",
        xmlns="http://www.imsproject.org/xsd/imscp_rootv1p1p2",
        **{"xmlns:adlcp": "http://www.adlnet.org/xsd/adlcp_rootv1p2"},
    )
    meta = ET.SubElement(m, "metadata")
    ET.SubElement(meta, "schema").text = "ADL SCORM"
    ET.SubElement(meta, "schemaversion").text = "1.2"
    org = ET.SubElement(
        ET.SubElement(m, "organizations", default="ORG"),
        "organization",
        identifier="ORG",
    )
    ET.SubElement(org, "title").text = d["name"]
    resources = ET.SubElement(m, "resources")
    weeks = {}
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        temp = Path(tmp) / "course.zip"
        with ZipFile(temp, "w", ZIP_DEFLATED) as z:
            z.writestr("progress.js", SCRIPT)
            for i, item in enumerate(ordered(d), 1):
                src = folder(root, item)
                movie = src / "lecture.mp4"
                if (
                    not movie.is_file()
                    or movie.is_symlink()
                    or not movie.stat().st_size
                ):
                    raise ValueError("Add a rendered MP4 for " + item["title"])
                data = db.read(src / "manifest.json")
                text = publishing.subtitles(data)
                prefix = f"lesson-{i:03}/"
                week = item["week"]
                if week not in weeks:
                    weeks[week] = ET.SubElement(org, "item", identifier=f"W{week}")
                    ET.SubElement(
                        weeks[week], "title"
                    ).text = f"Week {week} • {starts(d, week)}"
                entry = ET.SubElement(
                    weeks[week], "item", identifier=f"I{i}", identifierref=f"R{i}"
                )
                ET.SubElement(entry, "title").text = item["title"]
                resource = ET.SubElement(
                    resources,
                    "resource",
                    identifier=f"R{i}",
                    type="webcontent",
                    href=prefix + "index.html",
                    **{"adlcp:scormtype": "sco"},
                )
                z.writestr(prefix + "index.html", page(d, item, bool(text)))
                z.write(movie, prefix + "lecture.mp4", ZIP_STORED)
                files = ["progress.js", prefix + "index.html", prefix + "lecture.mp4"]
                if text:
                    vtt = re.sub(
                        r"(\d\d:\d\d:\d\d),(\d{3})",
                        r"\1.\2",
                        escape(text, quote=False).replace("--&gt;", "-->"),
                    )
                    z.writestr(prefix + "lecture.vtt", "WEBVTT\n\n" + vtt)
                    files.append(prefix + "lecture.vtt")
                for file in files:
                    ET.SubElement(resource, "file", href=file)
            ET.indent(m)
            z.writestr(
                "imsmanifest.xml",
                ET.tostring(m, encoding="utf-8", xml_declaration=True),
            )
        temp.replace(out)
