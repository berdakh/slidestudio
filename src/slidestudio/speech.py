import re


def glossary(text):
    terms = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        word, _, spoken = line.partition("=")
        if not word.strip() or not spoken.strip():
            raise ValueError("Use term = pronunciation on each line.")
        terms[word.strip()] = spoken.strip()
    return terms


def parts(text, terms=""):
    mapping = glossary(terms)
    pattern = (
        r"(?<!\w)(?:"
        + "|".join(map(re.escape, sorted(mapping, key=len, reverse=True)))
        + r")(?!\w)"
    )
    items = re.split(r"\[pause\s+(\d+(?:\.\d+)?)\]", text)
    if not any(x.strip() for x in items[::2]):
        raise ValueError("Enter some speech before generating narration.")
    for i, s in enumerate(items):
        if i % 2:
            if float(s) > 10:
                raise ValueError("Each pause can be at most 10 seconds.")
            yield float(s)
        elif s.strip():
            yield (
                re.sub(pattern, lambda m: mapping[m[0]], s.strip())
                if mapping
                else s.strip()
            )


def outdated(o, s, data):
    from .delivery import context, opening

    return o.get("narration") and (
        o.get("script") != s.get("notes", "")
        or o.get("speech", {}) != data.get("speech", {})
        or (
            "opening" in o
            and o["opening"]
            != opening(
                o.get("script", ""),
                data.get("speech", {}),
                o.get("voice", ""),
                **context(data, s),
            )
        )
    )


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()
UNITS = {
    "Hz": "hertz",
    "kHz": "kilohertz",
    "MHz": "megahertz",
    "μV": "microvolts",
    "µV": "microvolts",
    "mV": "millivolts",
    "ms": "milliseconds",
    "%": "percent",
    "mm": "millimeters",
    "kg": "kilograms",
    "EEG": "E E G",
    "CNN": "C N N",
    "fMRI": "functional M R I",
    "CI": "confidence interval",
}


def number(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (" " + ONES[n % 10] if n % 10 else "")
    for factor, label in ((1000000, "million"), (1000, "thousand"), (100, "hundred")):
        if n >= factor:
            return (
                number(n // factor)
                + " "
                + label
                + (" " + number(n % factor) if n % factor else "")
            )


def academic(text):
    """Speak English quantities without changing the stored script or captions."""
    text = re.sub(r"(?<=\d)\s*[–—-]\s*(?=\d)", " to ", text)
    text = re.sub(r"\b([a-zA-Z])\^2\b", r"\1 squared", text)
    text = re.sub(
        r"(?<!\d)(\d{1,3}(?:,\d{3})+)(?!\d)", lambda m: m[0].replace(",", ""), text
    )

    def read(m):
        sign, whole, frac = m.groups()
        decimals = (frac or "").rstrip("0")
        return (
            ("minus " if sign else "")
            + number(int(whole))
            + (" point " + " ".join(ONES[int(x)] for x in decimals) if decimals else "")
            + " "
        )

    text = re.sub(r"(?<![\w.])([-−]?)(\d{1,9})(?:\.(\d+))?(?!\d)", read, text)
    text = re.sub(r"%|\b(?:" + "|".join(UNITS) + r")\b", lambda m: UNITS[m[0]], text)
    return re.sub(r"\s+([.,;:!?])", r"\1", " ".join(text.split()))


def voice_text(text, terms=""):
    return " ".join(
        academic(x) if isinstance(x, str) else f"[pause {x}]"
        for x in parts(text, terms)
    )


PAUSES = {
    "slide_pause": 0.9,
    "paragraph_pause": 0.6,
    "point_pause": 0.35,
    "key_pause": 2.0,
    "ask_pause": 3.0,
}
# Written in the notes where students need time: [think] after a key idea, [ask] after a question to the class.
MARKS = {"think": "key_pause", "ask": "ask_pause"}
POINT = re.compile(r"^(?:[•◦▪‣●*–—-]|\(?\d{1,3}[.)])\s+")
CUE = r"\[(?:pause\s+\d+(?:\.\d+)?|think|ask)\]"


def gap(settings, key):
    value = float(settings.get(key, PAUSES[key]))
    if not 0 <= value <= 10:
        raise ValueError("Pauses must be between 0 and 10 seconds.")
    return value


def expand(text, settings):
    """Turn [think] and [ask] into the pause lengths chosen for the project."""
    return re.sub(
        r"\[(think|ask)\]", lambda m: f"[pause {gap(settings, MARKS[m[1]])}]", text
    )


def split_mark(line, settings):
    """A sentence and the seconds of silence its closing [think] or [ask] asks for."""
    found = re.search(r"\s*\[(think|ask)\]\s*$", line)
    return (line[: found.start()], gap(settings, MARKS[found[1]])) if found else (line, 0)


def plain(text):
    """The words of a script as captions and transcripts show them."""
    return re.sub(CUE, "", text).replace("**", "")


def blocks(text, settings):
    """Pair each script line with its leading silence. A written pause takes priority."""
    prev = ""
    prefix = ""
    rows = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if not re.sub(CUE, "", line).strip():
            if rows:
                rows[-1][0] += " " + line
                prev = rows[-1][0]
            else:
                prefix += line + " "
            continue
        line = prefix + line
        prefix = ""
        pause = 0
        if prev and not (re.search(CUE + r"$", prev) or re.match(CUE, line)):
            pause = gap(
                settings, "point_pause" if POINT.match(line) else "paragraph_pause"
            )
        rows.append([line, pause])
        prev = line
    return rows


def spoken_point(line):
    return re.sub(r"^([•◦▪‣●*–—-])\s+", "", line)


# Styles change silence only. Never prepend words to the lecturer's script.
STYLES = {
    "Professional": 0,
    "Conversational": 0.45,
    "Expressive": 0.65,
    "Storytelling": 0.8,
}


def question_pause(text, settings, voice):
    if not voice.startswith(("a", "b")) or re.search(CUE, text):
        return 0
    return STYLES.get(settings.get("style"), 0)


def paced(text, settings, voice="af_heart"):
    rows = blocks(text, settings)
    if not rows:
        return text
    delay = question_pause(text, settings, voice)
    if delay:
        for row in rows:
            row[0], found = re.subn(
                r"\?(?=\s|$)", f"? [pause {delay}]", row[0], count=1
            )
            if found:
                break
    return " ".join(
        (f"[pause {pause:.4f}] " if pause else "") + spoken_point(line)
        for line, pause in rows
    )


def tail_frames(slide, data):
    pages = data["slides"]
    current = next((i for i, p in enumerate(pages) if p is slide), len(pages) - 1)
    if not any(not p.get("omit") for p in pages[current + 1 :]):
        return 12
    if re.search(CUE + r"\s*$", slide.get("notes", "")):
        return 0
    return round(30 * gap(data.get("speech", {}), "slide_pause"))
