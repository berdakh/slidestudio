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
    return o.get("narration") and (
        o.get("script") != s.get("notes", "")
        or o.get("speech", {}) != data.get("speech", {})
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
